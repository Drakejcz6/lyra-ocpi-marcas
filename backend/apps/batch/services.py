"""Servicios de batch: creación de lotes con auditoría."""

import uuid
from typing import Any

from django.db import transaction

from apps.audit.services import AuditAction, record_audit_event
from apps.batch.models import BatchItemState, BatchJob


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
