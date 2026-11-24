"""Selectores de model_registry (consultas de solo lectura)."""

from django.core.exceptions import ValidationError

from apps.model_registry.models import ModelVersion


def list_versions(*, limit: int | None = None):
    """Versiones ordenadas por fecha de entrenamiento descendente."""
    qs = ModelVersion.objects.all().order_by("-trained_at")
    return qs[:limit] if limit else qs


def get_version_by_id(version_id: str) -> ModelVersion | None:
    """Busca una versión por PK (UUID string); None si no existe o es inválido."""
    try:
        return ModelVersion.objects.get(pk=version_id)
    except (ModelVersion.DoesNotExist, ValueError, TypeError, ValidationError):
        return None
