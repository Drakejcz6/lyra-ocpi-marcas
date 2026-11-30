"""App Celery del backend OCPI.

CABLEADO DEL CICLO DE VIDA DE LA IA EN EL WORKER (revisión 6), con la
distinción CRÍTICA entre el motor base (BETO/semántico/Tesseract — fork-safe
por CoW) y el GGUF del LLM (llama.cpp — estado mutable, NO fork-safe):

1. ``celeryd_init``     — corre en el proceso MASTER al arrancar, ANTES de
                          forkear los children (Linux prefork). Audita los
                          kill-switches y calienta SOLO el motor base vía
                          ``warmup_base`` (los children lo heredan vía CoW
                          con el singleton por proceso de ``get_ai_engine``,
                          registry rev 6). El
                          master JAMÁS carga el GGUF: su contexto de
                          llama.cpp es estado mutable (KV-cache, scratch,
                          locks, threadpool de ggml) y un objeto construido
                          antes del fork no se usa después. **Signal
                          principal del motor base.**
2. ``worker_process_init`` — corre en CADA child al arrancar (prefork).
                          Cierra las conexiones BD heredadas, completa el
                          warmup base si el master no llegó (no-op si se
                          heredó) y precarga el GGUF PRIVADO de este child:
                          ``reset_for_fork()`` (descarta el singleton
                          heredado — jamás se usa un contexto pre-fork) +
                          ``warmup_llm()`` — y precarga los catálogos del
                          análisis (glosario Niza + marcas de referencia).
                          Los pesos del GGUF se mapean
                          mmap file-backed: páginas COMPARTIDAS entre
                          children (no duplican RAM); el coste PRIVADO por
                          child es el contexto/KV-cache (~cientos de MB con
                          n_ctx 4096) — dimensionar ``-c`` con eso.
3. ``worker_ready``     — corre en el master DESPUÉS de que los children
                          estén listos. Fallback del motor base para
                          escenarios donde ``celeryd_init`` no disparó. En
                          pools SIN fork (``--pool=solo/threads``: Windows
                          dev, tests) este único proceso es también el
                          ejecutor: aquí se precarga el GGUF (no hay children
                          que lo carguen). En prefork NO toca el GGUF.

Los tres momentos llaman a helpers idempotentes con flags de PROCESO
separados (``_WARMUP_BASE_DONE`` / ``_WARMUP_LLM_DONE``): el child hereda
``_WARMUP_BASE_DONE=True`` (su warmup base es no-op) pero
``_WARMUP_LLM_DONE=False`` (cada child SIEMPRE carga su propio GGUF).

FORK SAFETY (BD): una conexión psycopg2 abierta NO es fork-safe. El warmup
del master abre una conexión antes del fork; los children la heredarían y
varios procesos escribirían en el MISMO socket TCP (errores intermitentes
del tipo 'unknown message type' / 'SSL SYSCALL'). El fixup Django de
Celery 5 ya descarta los fds heredados en ``worker_process_init``, pero esa
protección es un detalle del framework: aquí la hacemos explícita cerrando
las conexiones del master tras su warmup y en cada child al arrancar.

AUDIT DE KILL-SWITCHES (revisión 3): en ``celeryd_init`` el master audita
los modos de degradación de la IA (``AI_DISTINCTIVENESS_LLM_MODE="off"``,
``AI_RULE_FILTER_ENABLED=False``). Son modos de rollback/diagnóstico
legítimos, pero un worker de producción que arranque con el LLM apagado o
el filtro de reglas desactivado degrada la calidad del examen SIN que nadie
lo sepa: se emite un WARNING explícito por cada kill-switch activo, señal
directa para el monitoreo (justificación con evidencia: el verify demostró
que el LLM solo NO cumple el 16.1.b — 'RON' pasa con level=LOW si el filtro
está apagado). Con ``mode="off"`` el GGUF ni se precarga (RAM ahorrada en
modo rollback).

LÍMITES ANTI-CUELGUE (revisión 4; afirmación del re-encolado CORREGIDA en
la rev 6): ``CELERY_TASK_SOFT_TIME_LIMIT`` / ``CELERY_TASK_TIME_LIMIT`` en
settings (base.py), dimensionados SOBRE el presupuesto de batch. El soft
limit degrada graceful (el analizador captura SoftTimeLimitExceeded y cae a
la cadena previa); el hard limit SIGKILLa el child y el mensaje se ACEKA
sin re-encolar: con ``ACKS_LATE=True`` la pérdida del child produce
WorkerLostError, pero ``task_acks_on_failure_or_timeout=True`` (default)
reconoce el mensaje y ``reject_on_worker_lost=False`` (default) no lo
devuelve al broker. El expediente que queda huérfano en IN_ANALYSIS/QUEUED
lo recupera el beat ``revert_stale_analyses`` (schedule en base.py rev 6,
corte derivado de ``apps.exams.services.analysis_lock_ttl``) — NO una
re-entrega del broker, que nunca llega.

Sin esto, el primer job de cada worker paga el cold start (import torch +
sentence_transformers + carga del SentenceTransformer, ~15-40 s según OS/CPU,
y ~1-3 s extra del GGUF por child) durante el análisis visible al usuario.
Con esto, el coste se paga en el boot del worker, ANTES de aceptar tareas.

Referencia del fix: benchmark scripts/bench_analisis.py mostró cold/warm
= 50.68x (62.79 s vs 1.22 s) con el 90 % del cold start dentro de
``analyze_interferences`` por lazy init del motor.

REVISIÓN 6 (alineada con apps/exams/tasks.py rev 6 y registry rev 6):
- ``get_ai_engine`` ya no depende de ``@lru_cache``: singleton por proceso
  con doble chequeo bajo lock y ``reset_ai_engine()`` para tests (registry
  rev 6). Mismo ciclo de vida fork: el objeto construido aquí en el master
  se hereda por CoW; el GGUF sigue descartándose por child con
  ``reset_for_fork``.
- Los ejecutores (children prefork y procesos de pools sin fork) precargan
  además los catálogos del análisis (``_load_glossary_cached`` /
  ``_load_reference_trademarks_cached``, ambas ``@lru_cache`` por proceso
  en apps/exams/tasks.py): el primer job no paga la carga del glosario.
  Con ``--max-tasks-per-child`` el reciclaje de children repite esta carga
  (igual que la del GGUF): barato frente al cold start que evita.
- El expediente huérfano tras un SIGKILL del hard limit lo recupera el
  beat ``revert_stale_analyses``: el broker NO re-encola (corrección del
  párrafo de límites, que era falso en revs anteriores).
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

# Flags de PROCESO (no de instancia), separados porque sus ciclos de vida NO
# son el mismo: el master completa el BASE (los children lo heredan vía CoW)
# pero jamás el LLM; cada child hereda BASE=True y LLM=False, y su carga del
# GGUF es PRIVADA (reset_for_fork + mmap propio del contexto). No son
# thread-safe por sí solos, pero los signals de Celery se despachan
# secuencialmente al arrancar el worker (no hay concurrencia real aquí).
_WARMUP_BASE_DONE: bool = False
_WARMUP_LLM_DONE: bool = False


def _close_db_connections() -> None:
    """Cierra TODAS las conexiones BD del proceso actual, sin lanzar.

    Tras un fork, el socket de psycopg2 compartido entre procesos corrompe
    el protocolo PostgreSQL. El master no ejecuta tasks: no debe retener
    sockets que los children puedan heredar. En el child, cerrar la copia
    del fd NO rompe la copia del master (close() de un fd tras fork solo
    decrementa la referencia local).
    """
    try:
        from django.db import connections

        connections.close_all()
    except Exception as exc:  # noqa: BLE001 — no puede tumbar el warmup
        logger.debug("No se pudieron cerrar conexiones BD: %.200s", exc)


def _audit_kill_switches() -> None:
    """WARNING por cada kill-switch de IA activo al arrancar el worker.

    Los dos modos son mecanismos de rollback/diagnóstico válidos (por eso
    existen), pero deben ser VISIBLES: en producción un worker que arranca
    con el LLM apagado o el filtro de reglas desactivado produce exámenes
    degradados de forma silenciosa. El WARNING es la señal que el monitoreo
    puede alertar. Nunca lanza: es un audit, no un guard (apagarlos sigue
    siendo una decisión operativa legítima).
    """
    try:
        from django.conf import settings  # noqa: PLC0415 — import perezoso
    except Exception:  # noqa: BLE001 — sin Django configurado, nada que auditar
        return
    try:
        mode = str(getattr(settings, "AI_DISTINCTIVENESS_LLM_MODE", "always"))
        if mode.strip().lower() == "off":
            logger.warning(
                "AI_DISTINCTIVENESS_LLM_MODE='off': LLM de distintividad "
                "DESACTIVADO en este worker (modo rollback). Los exámenes "
                "saldrán por la cadena previa sin reglas ni decoración; "
                "verificar si es intencional antes de abrir a producción."
            )
        if not getattr(settings, "AI_RULE_FILTER_ENABLED", True):
            logger.warning(
                "AI_RULE_FILTER_ENABLED=False: filtro de reglas 16.1.b/c "
                "desactivado; los signos pasan DIRECTOS al LLM. Evidencia del "
                "verify: con el filtro apagado un genérico fuerte ('RON') "
                "saldría LOW en vez de NONE — revisar si es intencional."
            )
    except Exception as exc:  # noqa: BLE001 — el audit jamás tumba el boot
        logger.debug("Audit de kill-switches no pudo leer settings: %.200s", exc)


def _pool_forks() -> bool:
    """True si el pool ejecuta las tareas en PROCESOS HIJOS forkeados.

    ``app.conf.worker_pool`` refleja el ``--pool`` del CLI cuando llega a
    ``worker_ready`` (Celery aplica los overrides del comando sobre la conf).
    Default CONSERVADOR: cualquier pool distinto de solo/threads se trata
    como forkeado — el master no carga el GGUF y la carga queda cubierta por
    ``worker_process_init`` (si el pool lo dispara) o por el lazy-load de la
    primera tarea. Nunca lanza.
    """
    try:
        pool = str(getattr(app.conf, "worker_pool", "prefork") or "prefork")
        return pool.strip().lower() not in {"solo", "threads"}
    except Exception:  # noqa: BLE001 — conservador ante cualquier conf rara
        return True


def _do_warmup_base(signal_name: str) -> None:
    """Calienta BD + MOTOR BASE (BETO/semántico/Tesseract) — JAMÁS el GGUF.

    Idempotente por proceso (``_WARMUP_BASE_DONE``). En el engine con mixin
    (LlamaAIEngine) se invoca ``warmup_base`` — que NO toca el GGUF — y en
    los demás (Stub/Real) ``warmup``, que históricamente solo calienta el
    motor base. El orden en el master es: BD primero (paga el import de
    psycopg2 y el driver init), engine después; al final CIERRA la conexión
    (el llamador) para que ningún socket cruce el fork.
    """
    global _WARMUP_BASE_DONE
    if _WARMUP_BASE_DONE:
        logger.debug("[%s] warmup base ya completado.", signal_name)
        return

    t0 = time.perf_counter()
    logger.info("[%s] Calentando motor de IA + BD…", signal_name)
    try:
        # 1) BD: abre conexión (fresca: el llamador ya cerró las heredadas)
        #    y hace una query trivial. Paga el import de psycopg2 y el
        #    driver init en el boot, no en el primer job del usuario.
        from django.db import connection

        t_db = time.perf_counter()
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        logger.info("[%s] BD lista (%.2fs)", signal_name, time.perf_counter() - t_db)

        # 2) Motor de IA (SOLO la parte base: warmup_base si existe —
        #    LlamaAIEngine; warmup en Stub/Real, que no tienen GGUF).
        from apps.ai_engine.registry import get_ai_engine

        engine = get_ai_engine()
        base_warmup = getattr(engine, "warmup_base", None) or getattr(engine, "warmup", None)
        if callable(base_warmup):
            base_warmup()

        _WARMUP_BASE_DONE = True
        logger.info(
            "[%s] Worker listo en %.2fs.",
            signal_name,
            time.perf_counter() - t0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[%s] Warmup base falló (%.2fs): %s",
            signal_name,
            time.perf_counter() - t0,
            str(exc)[:200],
        )


def _do_warmup_llm(signal_name: str) -> None:
    """Precarga el GGUF de distintividad — SOLO en procesos ejecutores.

    Idempotente por proceso (``_WARMUP_LLM_DONE``, heredado False por los
    children: cada uno carga el suyo). Nunca lanza: un fallo se memoriza en
    el analizador (``_load_failed``) y el análisis degrada a la cadena
    previa hasta reiniciar el worker. Pasos:

      1. Guards de settings: ``AI_DISTINCTIVENESS_LLM_MODE="off"`` (rollback)
         => no se carga nada (INFO explícito, no WARNING: es una decisión
         operativa legítima ya auditada en el boot); ``AI_WARMUP_LLM_CHILDREN=False``
         => carga perezosa en la primera tarea de cada child (RAM diferida).
      2. ``reset_for_fork()`` ANTES de cargar: descarta el singleton heredado
         del master (un ``Llama`` pre-fork no se usa post-fork: contexto
         mutable de llama.cpp) y borra un ``_load_failed`` heredado (cada
         child merece su propia oportunidad: el master pudo arrancar antes
         de colocar el GGUF).
      3. ``warmup_llm()`` del engine (solo existe en el mixin: en Stub/Real
         es no-op y se marca el flag).
    """
    global _WARMUP_LLM_DONE
    if _WARMUP_LLM_DONE:
        logger.debug("[%s] warmup del LLM ya completado en este proceso.", signal_name)
        return
    try:
        from django.conf import settings  # noqa: PLC0415 — import perezoso

        mode = str(getattr(settings, "AI_DISTINCTIVENESS_LLM_MODE", "always"))
        if mode.strip().lower() == "off":
            logger.info(
                "[%s] AI_DISTINCTIVENESS_LLM_MODE='off': el GGUF de "
                "distintividad NO se precarga (modo rollback).",
                signal_name,
            )
            _WARMUP_LLM_DONE = True
            return
        if not bool(getattr(settings, "AI_DISTINCTIVENESS_LLM_ENABLED", True)):
            logger.info(
                "[%s] AI_DISTINCTIVENESS_LLM_ENABLED=False: el GGUF no se precarga.",
                signal_name,
            )
            _WARMUP_LLM_DONE = True
            return
        if not bool(getattr(settings, "AI_WARMUP_LLM_CHILDREN", True)):
            logger.info(
                "[%s] AI_WARMUP_LLM_CHILDREN=False: carga perezosa del GGUF "
                "(la primera tarea de cada child pagará el cold start).",
                signal_name,
            )
            _WARMUP_LLM_DONE = True
            return

        from apps.ai_engine.registry import get_ai_engine  # noqa: PLC0415

        engine = get_ai_engine()
        warmup_llm = getattr(engine, "warmup_llm", None)
        if not callable(warmup_llm):
            # Engine sin LLM (Stub/Real): nada que precargar.
            _WARMUP_LLM_DONE = True
            return

        # FORK-RESET antes de cargar: jamás usar el singleton heredado.
        try:
            from apps.distinctiveness.llm import reset_for_fork  # noqa: PLC0415

            reset_for_fork()
        except ImportError:
            logger.debug(
                "[%s] apps.distinctiveness.llm no disponible; sin reset_for_fork.",
                signal_name,
            )

        t_llm = time.perf_counter()
        warmup_llm()
        _WARMUP_LLM_DONE = True
        logger.info(
            "[%s] GGUF de distintividad listo para este proceso (%.2fs).",
            signal_name,
            time.perf_counter() - t_llm,
        )
    except Exception as exc:  # noqa: BLE001 — el warmup jamás aborta el boot
        logger.warning(
            "[%s] Warmup del LLM falló: %s",
            signal_name,
            str(exc)[:200],
        )


def _preload_catalogs(signal_name: str) -> None:
    """Precarga los catálogos del análisis (glosario Niza + marcas de ref).

    Ambos viven en ``@lru_cache`` por proceso (apps/exams/tasks.py): llenar
    aquí la cache — BD o .npy precomputed — evita que el PRIMER job pague la
    carga (la query del glosario puede ser la más cara del arranque). Es
    idempotente de facto (la cache memoriza el resultado) y jamás lanza: si
    falla, la tarea carga los catálogos igualmente en su sitio. Solo se
    invoca en PROCESOS EJECUTORES (children prefork y pools sin fork): el
    master no ejecuta tareas y no debe tocar BD ni numpy.
    """
    try:
        from apps.exams.tasks import (  # noqa: PLC0415 — import perezoso
            _load_glossary_cached,
            _load_reference_trademarks_cached,
        )

        t0 = time.perf_counter()
        glossary = _load_glossary_cached()
        refs = _load_reference_trademarks_cached()
        logger.info(
            "[%s] Catálogos del análisis listos (%.2fs): glossary=%d, refs=%d.",
            signal_name,
            time.perf_counter() - t0,
            len(glossary),
            len(refs),
        )
    except Exception as exc:  # noqa: BLE001 — la tarea los carga igualmente
        logger.warning("[%s] Precarga de catálogos falló: %.200s", signal_name, exc)


@celeryd_init.connect
def _warm_up_on_master(sender: object = None, **kwargs: object) -> None:
    """Signal principal del MOTOR BASE: master ANTES del fork.

    En Linux con ``--pool prefork``, el master importa Django, dispara este
    signal, calienta BD + motor base, y LUEGO forkea los children. Con el
    singleton por proceso de ``get_ai_engine()`` (registry rev 6), los
    children heredan la referencia al engine (CoW) y NO pagan cold start de
    BETO en su primer job. El GGUF
    NO se toca aquí: cada child carga el suyo en ``worker_process_init``
    (contexto de llama.cpp = estado mutable, no fork-safe).

    En Windows (``--pool solo`` o ``--pool threads``), no hay fork: este
    signal corre en el único proceso y deja el motor base listo; el GGUF
    llegará en ``worker_ready`` (no hay children que lo carguen).

    Al terminar cierra la conexión BD del master: el master no ejecuta
    tasks y así ningún socket puede cruzar el fork.
    """
    _audit_kill_switches()
    _do_warmup_base("celeryd_init")
    _close_db_connections()


@worker_process_init.connect
def _warm_up_on_child(sender: object = None, **kwargs: object) -> None:
    """Signal del CHILD (prefork): fork-reset + GGUF PRIVADO de este child.

    PRIMERO descarta las conexiones heredadas del master (el fixup Django
    de Celery ya lo hace, pero la invariante debe vivir en este archivo,
    no en un detalle del framework). Conexión fresca = exclusiva del child.

    Después, el warmup BASE es no-op si el master lo completó (flag
    heredado ``_WARMUP_BASE_DONE=True``) y RETRY si el master falló (flag
    heredado False: el child reintenta con su propia conexión).

    Finalmente el GGUF: ``reset_for_fork()`` + ``warmup_llm()`` SIEMPRE en
    cada child (flag ``_WARMUP_LLM_DONE`` heredado False) — los pesos viajan
    mmap file-backed (compartidos entre children) y el contexto/KV-cache es
    privado de este proceso. El audit de kill-switches NO se repite por
    child: heredan la configuración del master y duplicar el WARNING solo
    añadiría ruido.

    Por último precarga los catálogos del análisis (BD o .npy, barato): el
    primer job no paga la carga del glosario ni de las referencias.
    """
    _close_db_connections()
    _do_warmup_base("worker_process_init")
    _do_warmup_llm("worker_process_init")
    _preload_catalogs("worker_process_init")


@worker_ready.connect
def _warm_up_on_ready(sender: object = None, **kwargs: object) -> None:
    """Signal de última red: master DESPUÉS de que todos los children estén listos.

    Prácticamente no-op si ``celeryd_init`` funcionó, pero cubre el caso
    de configuración rara (workers que no pasan por ``celeryd_init``,
    extensiones de Celery, tests de integración). En pools SIN fork
    (solo/threads — Windows dev, tests) este único proceso es el ejecutor:
    aquí se precarga el GGUF (``worker_process_init`` no dispara sin fork).
    En prefork NO: los children ya cargaron el suyo y el master jamás
    ejecuta tasks. Cualquier conexión que abra aquí es post-fork: los
    children nunca la ven; se cierra igual para que el master quede sin
    sockets retenidos.
    """
    _do_warmup_base("worker_ready")
    if not _pool_forks():
        _do_warmup_llm("worker_ready")
        _preload_catalogs("worker_ready")
    _close_db_connections()
