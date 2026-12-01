"""Servicios de batch: creación de lotes, límites de operación y retención.

- `create_batch`: alta del lote a partir de expedientes YA existentes.
- `assert_batch_limits`: frontera única del límite de ítems por lote.
- `purge_old_batch_results`: retención de resultados de lotes.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import AuditAction, record_audit_event
from apps.batch.models import BatchItemState, BatchJob
from apps.common.exceptions import ApiError
from apps.common.retention import PurgeReport


@transaction.atomic
def create_batch(*, exams: list, created_by: Any = None, request: Any = None) -> BatchJob:
    """Crea el BatchJob con un ítem QUEUED por expediente y audita BATCH_UPLOADED.

    `exams` es la lista YA resuelta y validada (existencia, visibilidad y
    elegibilidad se comprueban en la vista vía `_resolve_exams_for_batch`).
    El ítem persiste `exam_id` y datos denormalizados (`exam_label`,
    `applicant_name`, `trademark_name`) para que el listado de progreso no
    requiera joins y sobreviva a borrados del exam.
    """
    job = BatchJob.objects.create(
        total_items=len(exams),
        created_by=created_by,
        results=[
            {
                "id": uuid.uuid4().hex,
                "exam_id": str(exam.pk),
                "exam_label": exam.file_number,
                "applicant_name": exam.applicant.name,
                "trademark_name": exam.trademark_name or "",
                "status": BatchItemState.QUEUED,
                "confidence": None,
                "error": None,
            }
            for exam in exams
        ],
    )
    record_audit_event(
        action=AuditAction.BATCH_UPLOADED,
        resource_type="batch",
        resource_id=str(job.pk),
        actor=created_by,
        target=f"lote-{str(job.pk)[:8]}",
        payload={
            "total": len(exams),
            "examIds": [str(exam.pk) for exam in exams],
        },
        request=request,
    )
    return job


def assert_batch_limits(*, item_count: int) -> None:
    """Límite duro de lote: cantidad de expedientes por lote.

    Lanza `ApiError 400 VALIDATION` con `details.reason` legible:

    - `BATCH_EMPTY`: 0 expedientes.
    - `BATCH_TOO_MANY_ITEMS`: `item_count > BATCH_MAX_FILES`.

    El límite `BATCH_MAX_FILES` (settings) solo puede ENDURECER el techo duro
    del contrato (MAX_ITEMS = 10), nunca superarlo.
    """
    if item_count <= 0:
        raise ApiError(
            code="VALIDATION",
            message="El lote no contiene expedientes.",
            status_code=400,
            details={"reason": "BATCH_EMPTY"},
        )
    max_items = int(settings.BATCH_MAX_FILES)
    if item_count > max_items:
        raise ApiError(
            code="VALIDATION",
            message=(
                f"El lote admite un máximo de {max_items} expedientes "
                f"(recibidos {item_count})."
            ),
            status_code=400,
            details={
                "reason": "BATCH_TOO_MANY_ITEMS",
                "maxItems": max_items,
                "received": item_count,
            },
        )


@transaction.atomic
def purge_old_batch_results(*, dry_run: bool = True, now: datetime | None = None) -> PurgeReport:
    """Elimina BatchJob fuera de la ventana RETENTION_BATCH_RESULTS_DAYS.

    Solo elimina el REGISTRO operacional del lote (job + results JSONField):
    los Exámenes agrupados son registros de negocio y NO se tocan. AuditEvent
    es append-only y nunca se borra ni se modifica.
    """
    reference = now or timezone.now()
    days = int(settings.RETENTION_BATCH_RESULTS_DAYS)
    cutoff = reference - timedelta(days=days)
    stale = BatchJob.objects.filter(created_at__lte=cutoff)
    candidates = stale.count()
    if dry_run:
        return PurgeReport(
            scope="batch_results",
            dry_run=True,
            cutoff=cutoff,
            candidates=candidates,
            affected=0,
        )
    if candidates == 0:
        return PurgeReport(
            scope="batch_results",
            dry_run=False,
            cutoff=cutoff,
            candidates=0,
            affected=0,
        )
    stale.delete()
    record_audit_event(
        action=AuditAction.BATCH_RESULTS_PURGED,
        resource_type="batch",
        resource_id="retention",
        actor=None,
        target=f"batch>{days}d",
        payload={"candidates": candidates, "affected": candidates, "cutoff": cutoff.isoformat()},
    )
    return PurgeReport(
        scope="batch_results",
        dry_run=False,
        cutoff=cutoff,
        candidates=candidates,
        affected=candidates,
    )