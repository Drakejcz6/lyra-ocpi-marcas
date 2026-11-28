"""Tasks de batch: procesamiento con presupuesto de tiempo y aislamiento por archivo.

Hallazgo P2.4: el lote tiene un presupuesto de tiempo explícito
(BATCH_TASK_TIMEOUT_SECONDS -> soft_time_limit capturable; +60 -> time_limit
duro no capturable como último recurso) y cada archivo se procesa en una
SUB-TAREA propia (`process_batch_file`) con su propio try/except: un fallo de
archivo marca el ítem FAILED y el lote continúa; un timeout finaliza el lote
en PARTIAL con detalle por archivo.

Concurrencia e idempotencia (se conservan las garantías previas):
- El worker reclama el lote con `select_for_update` + transición a PROCESSING
  en transacción atómica; una segunda ejecución simultánea (doble enqueue) ve
  PROCESSING/COMPLETED y termina sin duplicar trabajo.
- Cada sub-tarea reclama el ítem QUEUED -> PROCESSING bajo lock de fila: el
  mismo ítem nunca se procesa dos veces (reintentos no duplican exámenes).
- El estado de cada ítem vive en el JSONField `results` y cada escritura es
  una transacción corta con `select_for_update` (single-writer por lote).
- Un lote PARTIAL es re-ejecutable: solo se procesan los ítems QUEUED que
  quedaron pendientes (reanudación idempotente).
"""

import logging
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, cast

from celery import Task, shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.batch.models import BatchItemState, BatchJob, BatchState
from apps.batch.services import purge_old_batch_results
from apps.common.jobs import create_job

if TYPE_CHECKING:  # pragma: no cover
    from apps.exams.models import Applicant as ExamApplicant
    from apps.exams.models import Exam

logger = logging.getLogger("ocpi.batch")

# Presupuesto de tiempo del lote (hallazgo P2.4): el soft limit es capturable
# (permite finalizar en PARTIAL con detalle por archivo); el hard limit (+60 s)
# es SIGKILL del worker, no capturable, y solo acota cuelgues extremos.
_SOFT_LIMIT_SECONDS: int = int(settings.BATCH_TASK_TIMEOUT_SECONDS)
_HARD_LIMIT_SECONDS: int = _SOFT_LIMIT_SECONDS + 60

_TIMEOUT_ITEM_ERROR = "Tiempo límite del lote excedido; archivo no procesado (BATCH_TIMEOUT)."
_TIMEOUT_FILE_ERROR = "Tiempo límite excedido procesando el archivo (BATCH_FILE_TIMEOUT)."


def _resolve_applicant() -> "ExamApplicant":
    """Obtiene o crea el Applicant genérico para solicitudes de lote.

    Las apps de dominio se desarrollan en paralelo: se intenta primero el
    módulo de marcas y se cae al de exámenes si el modelo vive allí.
    """
    try:
        from apps.trademarks.models import Applicant  # type: ignore[attr-defined,no-redef]
    except ImportError:  # pragma: no cover - depende del agente de exámenes
        from apps.exams.models import Applicant  # type: ignore[no-redef]
    applicant, _ = Applicant.objects.get_or_create(name="Solicitante de lote")
    # El fallback dinámico (trademarks -> exams) deja el símbolo como Any para
    # mypy: se explicita el tipo de dominio real (exams.Applicant).
    return cast("ExamApplicant", applicant)


def _create_exam_for_item(*, job: BatchJob, batch_id: str, idx: int, file_name: str) -> "Exam":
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
    cambio de estado; el procesamiento largo ocurre fuera del lock. Los
    estados PENDING/FAILED/PARTIAL son reclamables (reanudación idempotente).
    """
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
    un ítem ya DONE (p. ej. al marcar los no procesados tras un timeout) es
    una operación nula, lo que hace seguro recorrer la lista completa.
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
        job.failed_files += 1
        job.save(update_fields=["results", "failed_files", "updated_at"])


@shared_task(
    bind=True,
    soft_time_limit=_SOFT_LIMIT_SECONDS,
    time_limit=_HARD_LIMIT_SECONDS,
    name="apps.batch.tasks.process_batch_file",
)
def process_batch_file(self: Task, batch_id: str, item_id: str) -> str:
    """Procesa UN archivo del lote (sub-tarea aislada, hallazgo P2.4).

    Reclama el ítem QUEUED -> PROCESSING bajo lock; el trabajo pesado (crear
    examen + análisis IA) corre FUERA del lock. Un fallo del archivo queda
    registrado en el ítem y NO aborta el lote. Un timeout (soft limit) marca
    el ítem y RE-LANZA la excepción para que el padre finalice el lote en
    PARTIAL con el detalle por archivo. Idempotente: un ítem no-QUEUED se
    salta (un reintento no duplica exámenes).
    """
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        item = _find_item(job, item_id)
        if item is None or item.get("status") != BatchItemState.QUEUED:
            logger.info("Ítem %s del lote %s no está QUEUED; se omite.", item_id, batch_id)
            return f"{batch_id}:{item_id}:skipped"
        idx = job.results.index(item)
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
    except SoftTimeLimitExceeded:
        _mark_item_failed(batch_id, item_id, error=_TIMEOUT_FILE_ERROR)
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
                exam_id=str(exam.pk),
                confidence=exam.ai_confidence,
                error=None,
            )
            job.processed_files += 1
            job.save(update_fields=["results", "processed_files", "updated_at"])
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

    Estados finales (hallazgo P2.4): COMPLETED si todos los archivos
    terminaron bien, FAILED si ninguno, PARTIAL si hubo éxitos y fallos
    mezclados — incluye el caso de timeout del lote, donde los archivos no
    procesados quedan FAILED con detalle BATCH_TIMEOUT. Con doble enqueue, la
    segunda ejecución pierde el reclamo y no duplica procesamiento.
    """
    job, claimed = _claim_batch(batch_id)
    if not claimed:
        logger.info("Lote %s ya en procesamiento/completado; ejecución omitida.", batch_id)
        return str(job.pk)

    queued_ids = [item["id"] for item in job.results if item.get("status") == BatchItemState.QUEUED]
    try:
        for item_id in queued_ids:
            # Sub-tarea EN LÍNEA (`apply`): aislamiento por archivo con
            # finalización determinista del lote (≤ MAX_FILES archivos; la vía
            # paralela con chord queda documentada como extensión futura).
            process_batch_file.apply(args=[batch_id, item_id])
    except SoftTimeLimitExceeded:
        # Presupuesto agotado: los archivos no procesados quedan FAILED con
        # detalle (los ya DONE/FAILED son operación nula para el marcador) y
        # el lote finaliza PARTIAL (hallazgo P2.4).
        for item_id in queued_ids:
            _mark_item_failed(batch_id, item_id, error=_TIMEOUT_ITEM_ERROR)
        logger.warning(
            "Timeout del lote %s tras procesar %s de %s archivos.",
            batch_id,
            job.processed_files,
            job.total_files,
        )

    _finalize_batch(batch_id)
    return batch_id


def _finalize_batch(batch_id: str) -> None:
    """Calcula y persiste el estado final del lote según sus ítems.

    DONE/FAILED/PARTIAL se derivan de los estados REALES de los ítems (no de
    contadores acumulados), lo que hace la finalización correcta también en
    reanudaciones de lotes PARTIAL/FAILED.
    """
    with transaction.atomic():
        job = BatchJob.objects.select_for_update().get(pk=batch_id)
        done = sum(1 for item in job.results if item.get("status") == BatchItemState.DONE)
        failed = sum(1 for item in job.results if item.get("status") == BatchItemState.FAILED)
        if done == 0 and failed == job.total_files:
            job.status = BatchState.FAILED
        elif failed == 0 and done == job.total_files:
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
    """Beat semanal (domingo 03:45, hallazgo P2.5): purga REAL de lotes viejos.

    Ejecuta la política de retención sin dry-run (la ventana y la política
    viven en settings/services). Nunca borra AuditEvent.
    """
    report = purge_old_batch_results(dry_run=False)
    logger.info("Retención de resultados de lotes: %s", asdict(report))
    return asdict(report)
