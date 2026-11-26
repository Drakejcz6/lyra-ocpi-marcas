"""Selectores de model_registry (consultas de solo lectura)."""

from django.core.exceptions import ValidationError
from django.db.models import Case, IntegerField, QuerySet, Value, When

from apps.model_registry.models import ModelVersion, VersionStatus

# Orden de lectura del panel ADMIN (hallazgo P2.7): la versión en producción
# (ACTIVE) primero, después las candidatas a despliegue (SHADOW) y al final el
# histórico (ARCHIVED); dentro de cada grupo, la más nueva primero.
_STATUS_ORDER = Case(
    When(status=VersionStatus.ACTIVE, then=Value(0)),
    When(status=VersionStatus.SHADOW, then=Value(1)),
    When(status=VersionStatus.ARCHIVED, then=Value(2)),
    default=Value(3),
    output_field=IntegerField(),
)


def list_versions(*, limit: int | None = None) -> QuerySet[ModelVersion]:
    """Versiones ordenadas ACTIVE -> SHADOW -> ARCHIVED, por fecha desc (P2.7).

    El frontend (`ModelVersionsPage`) consume el orden del backend tal cual:
    el operador ve PRIMERO qué versión está sirviendo tráfico y qué candidatas
    SHADOW esperan activación, sin re-ordenar en el cliente.
    """
    qs = ModelVersion.objects.all().order_by(_STATUS_ORDER, "-trained_at")
    return qs[:limit] if limit else qs


def get_version_by_id(version_id: str) -> ModelVersion | None:
    """Busca una versión por PK (UUID string); None si no existe o es inválido."""
    try:
        return ModelVersion.objects.get(pk=version_id)
    except (ModelVersion.DoesNotExist, ValueError, TypeError, ValidationError):
        return None
