"""Tasks de batch: disparan el análisis de IA de cada expediente del lote.

Decisión de esta PR: análisis SINCRÓNICO por ítem (idéntico al comportamiento
previo) para conservar `confidence` real en el `BatchItem`. Alternativa B
(trigger-and-forget con `start_analysis`) queda documentada como follow-up:
sería más rápida pero dejaría `confidence` siempre nulo y el lote terminaría
antes que las análisis.

Concurrencia e idempotencia:
- El worker reclama el lote con `select_for_update` + transición a PROCESSING
  en transacción atómica; un doble enqueue ve PROCESSING/COMPLETED y termina.
- Cada sub-tarea reclama el ítem QUEUED -> PROCESSING bajo lock de fila.
- El estado de cada ítem vive en `results`; cada escritura es una transacción
  corta con `select_for_update` (single-writer por lote).
- Un lote PARTIAL es re-ejecutable: solo se procesan los ítems QUEUED que
  quedaron pendientes.
"""

import logging
from dataclasses import asdict

from celery import Task, shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.batch.models import BatchItemState, BatchJob, BatchState
from apps.batch.services import purge_old_batch_results
from apps.common.jobs import create_job

logger = logging.getLogger("ocpi.batch")

# Presupuesto de tiempo del lote: soft limit capturable (permite finalizar en
# PARTIAL con detalle por ítem); hard limit (+60 s) es SIGKILL, no capturable.
_SOFT_LIMIT_SECONDS: int = int(settings.BATCH_TASK_TIMEOUT_SECONDS)
_HARD_LIMIT_SECONDS: int = _SOFT_LIMIT_SECONDS + 60

_TIMEOUT_ITEM_ERROR = "Tiempo límite del lote excedido; expediente no procesado (BATCH_TIMEOUT)."
_TIMEOUT_EXAM_ERROR = "Tiempo límite excedido procesando el expediente (BATCH_FILE_TIMEOUT)."


def _claim_batch(batch_id: str) -> tuple[BatchJob, bool]:
    """Reclama el lote para este worker con lock de fila (anti-doble-proceso)."""
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        if job.status in (BatchState.PROCESSING, BatchState.COMPLETED):
            return job, False
        job.status = BatchState.PROCESSING
        job.save(update_fields=["status", "updated_at"])
        return job, True


def _find_item(job: BatchJob, item_id: str) -> dict | None:
    """Localiza el dict del ítem dentro del JSONField `results` (o None)."""
    for item in job.results:
        if isinstance(item, dict) and item.get("id") == item_id:
            return item
    return None


def _mark_item_failed(batch_id: str, item_id: str, *, error: str) -> None:
    """Marca un ítem como FAILED (transición única) bajo lock de fila.

    Solo cuenta el fallo si el ítem estaba QUEUED/PROCESSING: llamarlo sobre
    un ítem ya DONE es operación nula.
    """
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        item = _find_item(job, item_id)
        if item is None or item.get("status") not in (
            BatchItemState.QUEUED,
            BatchItemState.PROCESSING,
        ):
            return
        item.update(status=BatchItemState.FAILED, error=error[:200])
        job.failed_items += 1
        job.save(update_fields=["results", "failed_items", "updated_at"])


@shared_task(
    bind=True,
    soft_time_limit=_SOFT_LIMIT_SECONDS,
    time_limit=_HARD_LIMIT_SECONDS,
    name="apps.batch.tasks.process_batch_file",
)
def process_batch_file(self: Task, batch_id: str, item_id: str) -> str:
    """Procesa UN expediente del lote (sub-tarea aislada).

    Reclama el ítem QUEUED -> PROCESSING bajo lock; el trabajo pesado (análisis
    de IA sobre el `Exam` ya existente) corre FUERA del lock. Un fallo del
    expediente queda registrado en el ítem y NO aborta el lote. Idempotente:
    un ítem no-QUEUED se salta (un reintento no duplica análisis).

    Nota de concurrencia: el padre invoca esta tarea con `.apply()` (en línea),
    por lo que el `soft_time_limit` que cuenta durante la ejecución es el del
    PADRE. El soft/hard limit propio del hijo solo aplica si en el futuro se
    enruta por cola real (chord/group). Ver comentario en `process_batch`.
    """
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        item = _find_item(job, item_id)
        if item is None or item.get("status") != BatchItemState.QUEUED:
            logger.info("Ítem %s del lote %s no está QUEUED; se omite.", item_id, batch_id)
            return f"{batch_id}:{item_id}:skipped"
        exam_id = item.get("exam_id")
        if not exam_id:
            logger.error("Ítem %s del lote %s sin exam_id; se marca FAILED.", item_id, batch_id)
        else:
            item["status"] = BatchItemState.PROCESSING
            job.save(update_fields=["results", "updated_at"])

    if not exam_id:
        _mark_item_failed(batch_id, item_id, error="El ítem no tiene exam_id.")
        return f"{batch_id}:{item_id}:failed"

    try:
        from apps.exams.models import Exam  # import diferido (anti-circular)
        from apps.exams.tasks import run_analysis

        exam = Exam.objects.get(pk=exam_id)
        analysis_job_id = create_job("Análisis por lote")
        run_analysis(str(exam.pk), analysis_job_id)  # ejecución sincrónica
        exam.refresh_from_db()
    except SoftTimeLimitExceeded:
        _mark_item_failed(batch_id, item_id, error=_TIMEOUT_EXAM_ERROR)
        logger.warning("Timeout procesando el ítem %s del lote %s.", item_id, batch_id)
        raise
    except Exception as exc:  # noqa: BLE001 - un ítem fallido no aborta el lote
        _mark_item_failed(batch_id, item_id, error=str(exc))
        logger.exception("Ítem %s del lote %s falló.", item_id, batch_id)
        return f"{batch_id}:{item_id}:failed"

    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        item = _find_item(job, item_id)
        if item is not None and item.get("status") == BatchItemState.PROCESSING:
            item.update(
                status=BatchItemState.DONE,
                confidence=exam.ai_confidence,
                error=None,
            )
            job.processed_items += 1
            job.save(update_fields=["results", "processed_items", "updated_at"])
    return f"{batch_id}:{item_id}:done"


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    acks_late=True,
    soft_time_limit=_SOFT_LIMIT_SECONDS,
    time_limit=_HARD_LIMIT_SECONDS,
    name="apps.batch.tasks.process_batch",
)
def process_batch(self: Task, batch_id: str) -> str:
    """Procesa los ítems QUEUED del lote y marca el estado global final.

    Estados finales: COMPLETED si todos terminaron bien, FAILED si ninguno,
    PARTIAL si hubo éxitos y fallos mezclados — incluye timeout del lote.
    """
    job, claimed = _claim_batch(batch_id)
    if not claimed:
        logger.info("Lote %s ya en procesamiento/completado; ejecución omitida.", batch_id)
        return str(job.pk)

    queued_ids = [item["id"] for item in job.results if item.get("status") == BatchItemState.QUEUED]
    try:
        for item_id in queued_ids:
            # Sub-tarea EN LÍNEA (`apply`): aislamiento por ítem con
            # finalización determinista del lote (≤ MAX_ITEMS ítems; la vía
            # paralela con chord queda documentada como extensión futura).
            # OJO: al invocarse con `apply`, el soft_limit que cuenta es el
            # del PADRE; un ítem lento que agote el presupuesto global provoca
            # que los QUEUED restantes (incluido el en vuelo) se marquen
            # FAILED en el `except` de abajo.
            process_batch_file.apply(args=[batch_id, item_id])
    except SoftTimeLimitExceeded:
        for item_id in queued_ids:
            _mark_item_failed(batch_id, item_id, error=_TIMEOUT_ITEM_ERROR)
        logger.warning(
            "Timeout del lote %s tras procesar %s de %s expedientes.",
            batch_id,
            job.processed_items,
            job.total_items,
        )

    _finalize_batch(batch_id)
    return batch_id


def _finalize_batch(batch_id: str) -> None:
    """Calcula y persiste el estado final del lote según sus ítems.

    DONE/FAILED/PARTIAL se derivan de los estados REALES de los ítems (no de
    contadores acumulados), lo que hace la finalización correcta también en
    reanudaciones de lotes PARTIAL/FAILED.

    Defensa en profundidad: `total_items == 0` no debería ocurrir (el
    serializer y `assert_batch_limits` lo bloquean antes), pero si alguna vez
    se relajan esas validaciones, este guard evita depender del "accidente"
    de la primera rama (`done == 0 and failed == total_items` con total 0).
    Se marca FAILED para que el lote vacío sea visible en el histórico y en
    las alertas operativas en lugar de pasar por COMPLETED silenciosamente.
    """
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        done = sum(1 for item in job.results if item.get("status") == BatchItemState.DONE)
        failed = sum(1 for item in job.results if item.get("status") == BatchItemState.FAILED)
        if job.total_items == 0:
            # Anomalía: no debería llegar aquí. Fallar ruidosamente.
            job.status = BatchState.FAILED
            logger.error(
                "Lote %s finalizado sin ítems (total_items=0); posible bug upstream.",
                batch_id,
            )
        elif done == 0 and failed == job.total_items:
            job.status = BatchState.FAILED
        elif failed == 0 and done == job.total_items:
            job.status = BatchState.COMPLETED
        else:
            job.status = BatchState.PARTIAL
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "finished_at", "updated_at"])
    logger.info(
        "Lote %s finalizado en %s (done=%s, failed=%s).", batch_id, job.status, done, failed
    )


@shared_task(name="apps.batch.tasks.purge_batch_results")
def purge_batch_results() -> dict[str, object]:
    """Beat semanal: purga REAL de lotes viejos (sin dry-run)."""
    report = purge_old_batch_results(dry_run=False)
    logger.info("Retención de resultados de lotes: %s", asdict(report))
    return asdict(report)