"""Selectores de batch (consultas de solo lectura)."""

from django.db.models import QuerySet

from apps.batch.models import BatchJob


def list_batches() -> QuerySet[BatchJob]:
    """Todos los lotes ordenados por createdAt descendente."""
    return BatchJob.objects.all().order_by("-created_at")


def get_batch(batch_id: str) -> BatchJob | None:
    """Busca un lote por PK (UUID string); None si no existe o es inválido."""
    try:
        return BatchJob.objects.get(pk=batch_id)
    except (BatchJob.DoesNotExist, ValueError, TypeError):
        return None
