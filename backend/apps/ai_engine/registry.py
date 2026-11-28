"""Registro del motor de IA activo (patrón Adapter) con allowlist anti-RCE.

La clase concreta se declara en AI_ENGINE_CLASS (settings) e implementa
apps.ai_engine.interfaces.AIEngine. Para integrar el modelo real solo hay
que escribir la clase, REGISTRARLA en AI_ENGINE_ALLOWLIST y cambiar la
variable de entorno.

Caché de proceso (@lru_cache): `get_ai_engine()` está decorado con
`@lru_cache(maxsize=1)` para que el worker Celery/gunicorn use UNA SOLA
instancia del motor por proceso. Sin esta caché, cada job creaba un
`RealAIEngine` nuevo con `_semantic_model = None` y `_embed_cache = {}`,
recargando el `SentenceTransformer` desde disco en cada análisis (cold
start distribuido: 50.68x cold/warm medido en scripts/bench_analisis.py,
ver fix). Con la caché, el modelo se carga UNA vez y todos los jobs
comparten instancia + caché de embeddings + warmup.

Exposición de `cache_clear()`: `@lru_cache` la genera automáticamente.
Los tests y `scripts/bench_analisis.py --clear-cache` pueden usarla para
simular cold start controlado (`get_ai_engine.cache_clear()`).

Mitigación de RCE (revisión senior): `import_string` importa la ruta indicada
y ejecuta el código de módulo/clase de esa ruta; con un .env comprometido,
AI_ENGINE_CLASS=os.system (o cualquier callable) permitiría ejecutar código
arriba en el worker Celery o en gunicorn. El orden defensivo es:

1. La ruta se valida CONTRA LA ALLOWLIST ANTES de importarla: una ruta no
   registrada jamás llega a import_string (no se importa, no se ejecuta).
2. `AI_ENGINE_ALLOWLIST_OVERRIDE` (env, coma-separada) amplía la allowlist
   SOLO en desarrollo/pruebas (`settings.DEBUG` True). En producción DEBUG es
   False hardcodeado en config/settings/prod.py: aunque el atacante que
   comprometió el .env setee también el override, este se IGNORA con warning
   (una segunda env var sería una segunda puerta con el mismo vector de
   ataque; el punto de extensión de producción es el código: PR que edita
   AI_ENGINE_ALLOWLIST).
3. Tras el import, se valida `isinstance(engine, AIEngine)` (defensa en
   profundidad contra rutas permitidas que no implementen la interfaz).
4. config/settings/prod.py falla AL ARRANCAR si AI_ENGINE_CLASS no está en
   la allowlist base (fail-fast: ni el worker ni gunicorn despliegan una
   configuración comprometida; ver prod.py y README §11.1).
"""

import logging
from functools import lru_cache
from typing import Final

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from apps.ai_engine.interfaces import AIEngine

logger = logging.getLogger("ocpi.ai_engine")

#: Rutas de motor permitidas (fuente de verdad). El equipo de ML registra aquí
#: su RealAIEngine en el PR de integración (paso previo documentado en
#: docs/REAL_AI_ENGINE.md §2); en producción la extensión es por código, no
#: por variables de entorno.
AI_ENGINE_ALLOWLIST: Final[frozenset[str]] = frozenset(
    {
        "apps.ai_engine.stub.StubAIEngine",
        "apps.ai_engine.real.RealAIEngine",
    }
)


def _effective_allowlist() -> frozenset[str]:
    """Allowlist efectiva según el entorno (dev/pruebas vs producción).

    El override AI_ENGINE_ALLOWLIST_OVERRIDE (coma-separada, leída en settings)
    se suma a la base SOLO con DEBUG=true (desarrollo/pruebas: dobles del motor
    en la suite, prototipos locales). En producción (DEBUG=false) se ignora y
    se registra un warning para que la configuración sobrante sea visible en
    los logs en lugar de dar una falsa sensación de efecto.
    """
    override: tuple[str, ...] = tuple(getattr(settings, "AI_ENGINE_ALLOWLIST_OVERRIDE", None) or ())
    if not override:
        return AI_ENGINE_ALLOWLIST
    extra = frozenset(path.strip() for path in override if path.strip())
    if settings.DEBUG:
        return AI_ENGINE_ALLOWLIST | extra
    logger.warning(
        "AI_ENGINE_ALLOWLIST_OVERRIDE está definida pero se IGNORA: solo es válida "
        "en desarrollo/pruebas (DEBUG=true). Para producción registre la clase en "
        "AI_ENGINE_ALLOWLIST (apps/ai_engine/registry.py) vía PR de integración."
    )
    return AI_ENGINE_ALLOWLIST


@lru_cache(maxsize=1)
def get_ai_engine() -> AIEngine:
    """Instancia el motor configurado; lanza ImproperlyConfigured si es inválido.

    Cacheado con ``@lru_cache(maxsize=1)``: el worker usa UNA SOLA instancia
    por proceso. Sin esta caché, cada ``run_analysis`` creaba un
    ``RealAIEngine`` nuevo → ``_semantic_model = None`` → recarga del
    ``SentenceTransformer`` desde disco en cada análisis (~0.3-4 s según OS,
    medido en el bench: run warm de 1.22 s con 0.65 s dentro de
    ``analyze_interferences`` por la recarga). Con la caché, el modelo se
    carga UNA vez y todos los jobs comparten instancia + ``_embed_cache`` +
    estado de warmup.

    Para simular cold start controlado (tests, bench ``--clear-cache``),
    llamar a ``get_ai_engine.cache_clear()``: la próxima invocación creará
    una instancia nueva y pagará el coste completo (aunque ``sys.modules``
    mantenga torch importado, así que solo se re-paga la carga del modelo,
    no el import).

    La validación de la allowlist ocurre ANTES de import_string: una ruta
    fuera de la allowlist no se importa (mitigación RCE por .env
    comprometido) y el error lista las rutas permitidas para operar el
    fallo sin ambigüedad.

    Nota de thread-safety: ``@lru_cache`` es thread-safe en CPython (GIL),
    pero dos hilos concurrentes pueden ejecutar ``engine_cls()`` dos veces
    si ambos missan la caché al mismo tiempo. En la práctica, el primer
    ``get_ai_engine()`` ocurre en ``worker_ready`` (single-thread) o en el
    primer job; con ``--concurrency > 1`` en prefork, cada child tiene su
    propia caché (no compartida, no hay contención). El peor caso (doble
    init en un arranque concurrente) es inocuo: ambas instancias son
    válidas y ``RealAIEngine`` es idempotente en ``__init__``.
    """
    engine_path = settings.AI_ENGINE_CLASS
    allowed = _effective_allowlist()
    if engine_path not in allowed:
        raise ImproperlyConfigured(
            f"AI_ENGINE_CLASS='{engine_path}' no está en la allowlist de motores de IA "
            "(mitigación RCE: solo se importan rutas registradas). Permitidos: "
            f"{', '.join(sorted(allowed))}. En desarrollo/pruebas existe "
            "AI_ENGINE_ALLOWLIST_OVERRIDE (requiere DEBUG=true); en producción "
            "registre la clase en AI_ENGINE_ALLOWLIST vía PR. Ver README §11.1."
        )
    engine_cls = import_string(engine_path)
    engine = engine_cls()
    if not isinstance(engine, AIEngine):
        raise TypeError(f"{engine_path} no implementa la interfaz AIEngine.")
    return engine
