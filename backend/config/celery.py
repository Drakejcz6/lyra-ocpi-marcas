"""App Celery del backend OCPI.

Incluye tres signals que calientan el motor de IA en distintos momentos del
ciclo de vida del worker. Los tres llaman al mismo helper idempotente
(``_do_warmup``), que es no-op tras el primer éxito:

1. ``celeryd_init``     — corre en el proceso MASTER al arrancar, ANTES de
                          forkear los children (Linux prefork). Con
                          ``@lru_cache`` en ``get_ai_engine()``, los children
                          heredan la instancia vía CoW: todos calientes al
                          arrancar. **Este es el signal principal.**
2. ``worker_ready``     — corre en el master DESPUÉS de que todos los
                          children estén listos. Fallback para escenarios
                          donde ``celeryd_init`` no disparó (p. ej. solo
                          pool en Windows, threads).
3. ``worker_process_init`` — corre en CADA child al arrancar. Fallback para
                          Linux prefork si ``celeryd_init`` no se heredó
                          (fork tardío, spawn en macOS). Con ``@lru_cache``,
                          es no-op si el master ya calentó y se heredó.

Sin esto, el primer job de cada worker paga el cold start (import torch +
sentence_transformers + carga del SentenceTransformer, ~15-40 s según OS/CPU)
durante el análisis visible al usuario. Con esto, el coste se paga en el
boot del worker, ANTES de aceptar tareas. El primer job del worker encuentra
el motor caliente y la UI no ve "Procesando… (etapa silenciosa)".

Referencia del fix: benchmark scripts/bench_analisis.py mostró cold/warm
= 50.68x (62.79 s vs 1.22 s) con el 90 % del cold start dentro de
``analyze_interferences`` por lazy init del motor.
"""

import logging
import os
import time

from celery import Celery
from celery.signals import celeryd_init, worker_process_init, worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("ocpi")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

logger = logging.getLogger("ocpi.exams")

# Flag de proceso (no de instancia): una vez que el master o un child
# completó el warmup, los signals posteriores son no-op. No es
# thread-safe por sí solo, pero los signals de Celery se despachan
# secuencialmente al arrancar el worker (no hay concurrencia real aquí).
_WARMUP_DONE: bool = False


def _do_warmup(signal_name: str) -> None:
    global _WARMUP_DONE
    if _WARMUP_DONE:
        logger.debug("[%s] warmup ya completado.", signal_name)
        return

    t0 = time.perf_counter()
    logger.info("[%s] Calentando motor de IA + BD…", signal_name)
    try:
        # 1) BD: abre conexión y hace una query trivial. Paga el schema cache
        #    de psycopg2 en el boot, no en el primer job del usuario.
        from django.db import connection

        t_db = time.perf_counter()
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        logger.info("[%s] BD lista (%.2fs)", signal_name, time.perf_counter() - t_db)

        # 2) Motor de IA
        from apps.ai_engine.registry import get_ai_engine

        engine = get_ai_engine()
        warmup = getattr(engine, "warmup", None)
        if callable(warmup):
            warmup()

        _WARMUP_DONE = True
        logger.info(
            "[%s] Worker listo en %.2fs.",
            signal_name,
            time.perf_counter() - t0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[%s] Warmup falló (%.2fs): %s",
            signal_name,
            time.perf_counter() - t0,
            str(exc)[:200],
        )


@celeryd_init.connect
def _warm_up_on_master(sender: object = None, **kwargs: object) -> None:
    """Signal principal: master ANTES del fork. Los children heredan la caché.

    En Linux con ``--pool prefork``, el master importa Django, dispara este
    signal, calienta el motor, y LUEGO forkea los children. Con
    ``@lru_cache`` en ``get_ai_engine()``, los children heredan la referencia
    al engine (CoW) y NO pagan cold start en su primer job.

    En Windows (``--pool solo`` o ``--pool threads``), no hay fork: este
    signal corre en el único proceso y deja el motor listo para todos los
    jobs.
    """
    _do_warmup("celeryd_init")


@worker_process_init.connect
def _warm_up_on_child(sender: object = None, **kwargs: object) -> None:
    """Signal de fallback: cada child al arrancar (Linux prefork).

    No-op si ``celeryd_init`` ya calentó el motor y el child lo heredó
    (caso normal en fork). Cubre el escenario donde el child no heredó la
    caché (spawn, fork tardío) y el de tests que arrancan un worker
    aislado sin pasar por ``celeryd_init``.
    """
    _do_warmup("worker_process_init")


@worker_ready.connect
def _warm_up_on_ready(sender: object = None, **kwargs: object) -> None:
    """Signal de última red: master DESPUÉS de que todos los children estén listos.

    Prácticamente no-op si ``celeryd_init`` funcionó, pero cubre el caso
    de configuración rara (workers que no pasan por ``celeryd_init``,
    extensiones de Celery, tests de integración).
    """
    _do_warmup("worker_ready")
