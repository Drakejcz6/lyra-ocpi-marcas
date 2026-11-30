"""Registro del motor de IA — una instancia POR PROCESO (revisión 6).

CONTRATO (sin cambios funcionales respecto a la rev 5):
- La clase se resuelve de ``settings.AI_ENGINE_CLASS`` (ruta punteada,
  default ``apps.ai_engine.stub.StubAIEngine``) y se valida contra la
  allowlist ANTES de importarla (mitigación RCE documentada en base.py).
- ``AI_ENGINE_ALLOWLIST_OVERRIDE`` (lista) se honra SOLO con DEBUG=True;
  en producción se ignora con WARNING.

QUÉ CAMBIA EN LA REV 6 (Parche B):
- El ``@lru_cache`` sobre ``get_ai_engine()`` se sustituye por un singleton
  explícito de módulo con doble chequeo bajo ``threading.Lock``. El
  comportamiento es EL MISMO — una instancia por proceso, que ``lru_cache``
  ya garantizaba (la afirmación previa de que el motor se recargaba por
  tarea era incorrecta y se retira) — pero gana:
    * ``reset_ai_engine()`` explícito para tests (antes:
      ``get_ai_engine.cache_clear()``, acoplado a los internals de
      lru_cache);
    * sección crítica visible para pools con hilos / EAGER concurrente:
      dos hilos que llegan a la vez no construyen dos motores ni cargan dos
      GGUF;
    * el ciclo de vida fork documentado en UN sitio.

CICLO DE VIDA FORK (ver config/celery.py rev 6):
- MASTER prefork: ``celeryd_init`` llama aquí por primera vez → construye y
  calienta el motor BASE; los CHILDREN heredan el objeto por CoW (el global
  de módulo sobrevive al fork, igual que la caché de lru_cache). El GGUF
  NUNCA se carga en el master: cada child lo descarta con
  ``reset_for_fork()`` (apps/distinctiveness/llm.py) y carga el suyo en
  ``worker_process_init``.
- EAGER (runserver/tests sin Redis): primera llamada de la primera tarea.
- ``--max-tasks-per-child``: el child nuevo hereda el singleton (CoW) — no
  hay rebuild del motor base; el reciclaje de memoria lo gestiona el SO.
"""

from __future__ import annotations

import importlib
import logging
import os
import threading
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger("ocpi.ai_engine")

__all__ = ["AI_ENGINE_ALLOWLIST", "get_ai_engine", "reset_ai_engine"]

# ── RECONSTRUCCIÓN A RECONCILIAR ────────────────────────────────────────────
# Este frozenset es la única pieza RECONSTRUIDA del fichero (el registry real
# nunca se llegó a pegar en el hilo): dejad aquí las rutas EXACTAS que tenga
# vuestra allowlist real. La primera es el default de base.py y garantiza el
# arranque; las otras dos son las clases que el cableado rev 4 menciona
# (engine real y engine con mixin de llama.cpp).
AI_ENGINE_ALLOWLIST: frozenset[str] = frozenset(
    {
        "apps.ai_engine.stub.StubAIEngine",
        "apps.ai_engine.real.RealAIEngine",
        "apps.ai_engine.llama.LlamaAIEngine",
    }
)

_engine_singleton: Any | None = None
_engine_lock = threading.Lock()


def _resolve_engine_class() -> type:
    """Resuelve y valida ``AI_ENGINE_CLASS`` contra la allowlist (RCE guard).

    La validación corre UNA vez por proceso (dentro de la construcción del
    singleton): la config no puede cambiar bajo los pies del worker sin un
    restart, y las llamadas calientes no pagan nada.
    """
    engine_path = str(getattr(settings, "AI_ENGINE_CLASS", "")).strip()
    if not engine_path:
        raise ImproperlyConfigured(
            "AI_ENGINE_CLASS no está definido: el registry no sabe qué motor "
            "instanciar (default esperado: apps.ai_engine.stub.StubAIEngine)."
        )

    override = tuple(getattr(settings, "AI_ENGINE_ALLOWLIST_OVERRIDE", ()) or ())
    debug = bool(getattr(settings, "DEBUG", False))
    if override:
        if debug:
            allowed = {str(p).strip() for p in override if str(p).strip()}
            logger.warning(
                "AI_ENGINE_ALLOWLIST_OVERRIDE en uso (SOLO válido en dev): %s",
                ", ".join(sorted(allowed)),
            )
        else:
            # Contrato de base.py: en producción (DEBUG=False) se ignora con warning.
            logger.warning(
                "AI_ENGINE_ALLOWLIST_OVERRIDE=%s IGNORADO: solo se honra con "
                "DEBUG=True (producción usa la allowlist del código).",
                ",".join(str(p) for p in override),
            )
            allowed = set(AI_ENGINE_ALLOWLIST)
    else:
        allowed = set(AI_ENGINE_ALLOWLIST)

    if engine_path not in allowed:
        raise ImproperlyConfigured(
            f"AI_ENGINE_CLASS='{engine_path}' no está en la allowlist de "
            f"motores ({sorted(allowed)}). RCE guard: solo se instancian "
            "clases explícitamente permitidas."
        )

    module_path, _, class_name = engine_path.rpartition(".")
    if not module_path:
        raise ImproperlyConfigured(
            f"AI_ENGINE_CLASS='{engine_path}' no es una ruta punteada válida."
        )
    try:
        module = importlib.import_module(module_path)
        cls = getattr(module, class_name)
    except (ImportError, AttributeError) as exc:
        raise ImproperlyConfigured(
            f"AI_ENGINE_CLASS='{engine_path}' no se pudo importar: {exc}"
        ) from exc
    if not callable(cls):
        raise ImproperlyConfigured(
            f"AI_ENGINE_CLASS='{engine_path}' no apunta a una clase instanciable."
        )
    return cls


def _build_engine() -> Any:
    """Construye el motor (UNA vez por proceso, bajo lock)."""
    cls = _resolve_engine_class()
    return cls()


def get_ai_engine() -> Any:
    """Instancia única POR PROCESO, construcción perezosa (rev 6).

    Doble chequeo: la lectura sin lock es la ruta caliente (asignación de
    global atómica en CPython); el lock solo se toma en el primer arranque.
    """
    global _engine_singleton
    if _engine_singleton is None:
        with _engine_lock:
            if _engine_singleton is None:
                _engine_singleton = _build_engine()
                logger.info(
                    "Motor IA construido: %s (pid=%s)",
                    type(_engine_singleton).__name__,
                    os.getpid(),
                )
    return _engine_singleton


def reset_ai_engine() -> None:
    """Solo tests/harness: libera la instancia (antes: ``cache_clear()``).

    En worker real NUNCA se llama: el reciclaje lo hace el SO/Celery
    (``--max-tasks-per-child``) y el GGUF se gestiona por-child con
    ``reset_for_fork()`` en apps/distinctiveness/llm.py, no aquí.
    """
    global _engine_singleton
    with _engine_lock:
        _engine_singleton = None
