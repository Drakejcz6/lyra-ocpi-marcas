"""Registro del motor de IA activo (patrón Adapter) con allowlist anti-RCE.

La clase concreta se declara en AI_ENGINE_CLASS (settings) e implementa
apps.ai_engine.interfaces.AIEngine. Para integrar el modelo real solo hay
que escribir la clase, REGISTRARLA en AI_ENGINE_ALLOWLIST y cambiar la
variable de entorno.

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


def get_ai_engine() -> AIEngine:
    """Instancia el motor configurado; lanza ImproperlyConfigured si es inválido.

    La validación de la allowlist ocurre ANTES de import_string: una ruta fuera
    de la allowlist no se importa (mitigación RCE por .env comprometido) y el
    error lista las rutas permitidas para operar el fallo sin ambigüedad.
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
