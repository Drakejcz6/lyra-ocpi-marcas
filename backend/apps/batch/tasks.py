"""Task de batch: crea un examen por archivo y ejecuta el análisis sincrónico.

El análisis se llama DIRECTAMENTE (`run_analysis(exam_id, job_id)`, tarea del
agente de exámenes) dentro de la tarea del worker: cada ítem avanza en el
JSONField `results` de forma independiente e idempotente (solo se procesan los
ítems QUEUED, de modo que un reintento del worker no duplica exámenes).

Concurrencia: el worker "reclama" el lote con `select_for_update` +
transición a PROCESSING en transacción atómica; una segunda ejecución
simultánea (doble enqueue) ve PROCESSING y termina sin duplicar trabajo.
"""

import logging
from pathlib import Path

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.batch.models import BatchItemState, BatchJob, BatchState
from apps.common.jobs import create_job

logger = logging.getLogger("ocpi.batch")


def _resolve_applicant():
    """Obtiene o crea el Applicant genérico para solicitudes de lote.

    Las apps de dominio se desarrollan en paralelo: se intenta primero el
    módulo de marcas y se cae al de exámenes si el modelo vive allí.
    """
    try:
        from apps.trademarks.models import Applicant  # type: ignore[no-redef]
    except ImportError:  # pragma: no cover - depende del agente de exámenes
        from apps.exams.models import Applicant  # type: ignore[no-redef]
    applicant, _ = Applicant.objects.get_or_create(name="Solicitante de lote")
    return applicant


def _create_exam_for_item(*, job: BatchJob, batch_id: str, idx: int, file_name: str):
    """Crea el Exam en estado PENDING para un ítem del lote."""
    from apps.exams.models import Exam  # import diferido (agente 2-a)

    stem = Path(file_name).stem.strip()
    return Exam.objects.create(
        file_number=f"BATCH-{batch_id[:8].upper()}-{idx + 1:02d}",
        trademark_name=stem or "Solicitud de lote",
        sign_type="WORD",
        applicant=_resolve_applicant(),
        niza_class=25,
        status="PENDING",
        filed_at=timezone.now().date(),
        created_by=job.created_by,
        notes="Ingresado por procesamiento por lotes",
    )


def _claim_batch(batch_id: str) -> tuple[BatchJob, bool]:
    """Reclama el lote para este worker con lock de fila (regla anti-doble-proceso).

    Devuelve (job, claimed): claimed=False si otro worker ya lo tomó
    (PROCESSING) o ya terminó (COMPLETED). La transacción es corta: solo el
    cambio de estado; el procesamiento largo ocurre fuera del lock.
    """
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        if job.status in (BatchState.PROCESSING, BatchState.COMPLETED):
            return job, False
        job.status = BatchState.PROCESSING
        job.save(update_fields=["status", "updated_at"])
        return job, True


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    acks_late=True,
    name="apps.batch.tasks.process_batch",
)
def process_batch(self, batch_id: str) -> str:
    """Procesa los ítems QUEUED del lote y marca el estado global final.

    Idempotente: los ítems PROCESSING/DONE/FAILED se saltan; el lote queda
    COMPLETED (o FAILED si todos los ítems fallaron). Con doble enqueue, la
    segunda ejecución pierde el reclamo y no duplica procesamiento.
    """
    job, claimed = _claim_batch(batch_id)
    if not claimed:
        logger.info("Lote %s ya en procesamiento/completado; ejecución omitida.", batch_id)
        return str(job.pk)

    for idx, item in enumerate(job.results):
        if item.get("status") != BatchItemState.QUEUED:
            continue
        item["status"] = BatchItemState.PROCESSING
        job.save(update_fields=["results", "updated_at"])
        try:
            from apps.exams.tasks import run_analysis  # import diferido (agente 2-a)

            exam = _create_exam_for_item(
                job=job, batch_id=batch_id, idx=idx, file_name=item["file_name"]
            )
            analysis_job_id = create_job("Análisis por lote")
            run_analysis(str(exam.pk), analysis_job_id)  # ejecución sincrónica
            exam.refresh_from_db()
            item.update(
                status=BatchItemState.DONE,
                exam_id=str(exam.pk),
                confidence=exam.ai_confidence,
            )
            job.processed_files += 1
        except Exception as exc:  # noqa: BLE001 - un ítem fallido no aborta el lote
            item.update(status=BatchItemState.FAILED, error=str(exc)[:200])
            job.failed_files += 1
            logger.exception("Ítem %s del lote %s falló", item.get("id"), batch_id)
        job.save(update_fields=["results", "processed_files", "failed_files", "updated_at"])

    if job.processed_files == 0 and job.failed_files == job.total_files:
        job.status = BatchState.FAILED
    else:
        job.status = BatchState.COMPLETED
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "finished_at", "updated_at"])
    return str(job.pk)
