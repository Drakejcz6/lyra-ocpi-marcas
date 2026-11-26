"""Servicios de batch: creación de lotes, límites de operación y retención.

- `create_batch`: alta del lote con auditoría (sin cambios).
- `assert_batch_limits`: frontera única de los límites P2.4 (cantidad, tamaño
  por archivo y total), compartida por la vía multipart (BatchUploadSerializer)
  y la vía JSON stub (BatchUploadView) — sin duplicar la regla de negocio.
- `purge_old_batch_results`: retención de resultados de lotes (hallazgo P2.5).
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
def create_batch(*, file_names: list[str], created_by: Any = None, request: Any = None) -> BatchJob:
    """Crea el BatchJob con un ítem QUEUED por archivo y audita BATCH_UPLOADED."""
    job = BatchJob.objects.create(
        total_files=len(file_names),
        created_by=created_by,
        results=[
            {
                "id": uuid.uuid4().hex,
                "file_name": name,
                "status": BatchItemState.QUEUED,
                "exam_id": None,
                "confidence": None,
                "error": None,
            }
            for name in file_names
        ],
    )
    record_audit_event(
        action=AuditAction.BATCH_UPLOADED,
        resource_type="batch",
        resource_id=str(job.pk),
        actor=created_by,
        target=f"lote-{str(job.pk)[:8]}",
        payload={"total": len(file_names)},
        request=request,
    )
    return job


def assert_batch_limits(*, file_count: int, file_sizes: list[int] | None = None) -> None:
    """Límites duros de lote (hallazgo P2.4): frontera única para ambas vías.

    La regla vive en services (no duplicada en serializer ni vista). Lanza
    `ApiError 400 VALIDATION` con `details.reason` legible por el frontend:

    - `BATCH_EMPTY`: 0 archivos.
    - `BATCH_TOO_MANY_FILES`: `file_count > BATCH_MAX_FILES`.
    - `BATCH_FILE_TOO_LARGE`: algún tamaño > `BATCH_MAX_FILE_MB` (solo multipart;
      la vía JSON stub no transporta bytes).
    - `BATCH_TOTAL_TOO_LARGE`: suma de tamaños > `BATCH_MAX_TOTAL_MB` (ídem).

    El orden es deliberado (rechazo barato primero): cantidad -> tamaño por
    archivo -> total; la validación profunda por magic bytes (P2.3) corre
    después en el serializer.
    """
    max_files = int(settings.BATCH_MAX_FILES)
    if file_count <= 0:
        raise ApiError(
            code="VALIDATION",
            message="El lote no contiene archivos.",
            status_code=400,
            details={"reason": "BATCH_EMPTY"},
        )
    if file_count > max_files:
        raise ApiError(
            code="VALIDATION",
            message=(f"El lote admite un máximo de {max_files} archivos (recibidos {file_count})."),
            status_code=400,
            details={
                "reason": "BATCH_TOO_MANY_FILES",
                "maxFiles": max_files,
                "received": file_count,
            },
        )
    if file_sizes is None:
        return
    max_file_mb = int(settings.BATCH_MAX_FILE_MB)
    max_file_bytes = max_file_mb * 1024 * 1024
    if any(size > max_file_bytes for size in file_sizes):
        raise ApiError(
            code="VALIDATION",
            message=f"Cada archivo admite un máximo de {max_file_mb} MB.",
            status_code=400,
            details={"reason": "BATCH_FILE_TOO_LARGE", "maxFileMb": max_file_mb},
        )
    max_total_mb = int(settings.BATCH_MAX_TOTAL_MB)
    total_bytes = sum(file_sizes)
    total_mb = round(total_bytes / (1024 * 1024), 1)
    if total_bytes > max_total_mb * 1024 * 1024:
        raise ApiError(
            code="VALIDATION",
            message=(
                f"El lote admite un máximo total de {max_total_mb} MB "
                f"(recibidos {total_mb} MB)."
            ),
            status_code=400,
            details={
                "reason": "BATCH_TOTAL_TOO_LARGE",
                "maxTotalMb": max_total_mb,
                "totalMb": total_mb,
            },
        )


@transaction.atomic
def purge_old_batch_results(*, dry_run: bool = True, now: datetime | None = None) -> PurgeReport:
    """Elimina BatchJob fuera de la ventana RETENTION_BATCH_RESULTS_DAYS (P2.5).

    Solo elimina el REGISTRO operacional del lote (job + results JSONField):
    los Exámenes creados por el lote son registros de negocio y NO se tocan.
    AuditEvent es append-only y nunca se borra ni se modifica. Toda purga real
    queda auditada con BATCH_RESULTS_PURGED en la MISMA transacción; con
    dry_run=True (seguro por defecto) solo cuenta candidatos.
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
