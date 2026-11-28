"""Selectores de auditoría."""

from django.db.models import QuerySet

from apps.audit.models import AuditEvent


def for_exam(exam_id: str) -> QuerySet[AuditEvent]:
    """Eventos asociados a un examen, del más reciente al más antiguo."""
    return AuditEvent.objects.filter(resource_type="exam", resource_id=str(exam_id)).order_by("-pk")


def for_admin(*, action: str = "", resource_type: str = "") -> QuerySet[AuditEvent]:
    """Bitácora global para el administrador, con filtros opcionales."""
    qs = AuditEvent.objects.select_related("actor").order_by("-pk")
    if action:
        qs = qs.filter(action=action)
    if resource_type:
        qs = qs.filter(resource_type=resource_type)
    return qs
