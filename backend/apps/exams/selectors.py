"""Selectores de exámenes: visibilidad por rol, filtros y ordenamiento."""

from typing import TYPE_CHECKING

import django_filters
from django.db.models import Q, QuerySet

from apps.common.permissions import ROLE_EXAMINER, ROLE_SUPERVISOR
from apps.exams.models import Exam, ExamStatus

if TYPE_CHECKING:  # pragma: no cover
    from apps.accounts.models import User


def visible_to(user: "User") -> QuerySet[Exam]:
    """Exámenes visibles según el rol del usuario autenticado.

    - EXAMINER: los asignados a él y los sin asignar (bandeja compartida).
    - SUPERVISOR: todos los expedientes.
    - No autenticado: ninguno.
    """
    if not getattr(user, "is_authenticated", False):
        return Exam.objects.none()

    role = getattr(user, "role", None)
    if role == ROLE_SUPERVISOR:
        return Exam.objects.all()
    if role == ROLE_EXAMINER:
        return Exam.objects.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    return Exam.objects.none()


class ExamFilter(django_filters.FilterSet):
    """Filtros de GET /api/v1/exams con los nombres exactos del contrato."""

    status = django_filters.ChoiceFilter(choices=ExamStatus.choices)
    nizaClass = django_filters.NumberFilter(field_name="niza_class")
    dateFrom = django_filters.DateFilter(field_name="filed_at", lookup_expr="gte")
    search = django_filters.CharFilter(method="filter_search")
    confidence = django_filters.ChoiceFilter(
        choices=(("all", "Todas"), ("low", "Baja"), ("medium", "Media"), ("high", "Alta")),
        method="filter_confidence",
    )

    class Meta:
        model = Exam
        fields: tuple[str, ...] = ()

    def filter_search(self, queryset: QuerySet[Exam], name: str, value: str) -> QuerySet[Exam]:
        """Búsqueda textual por expediente, marca o solicitante."""
        if not value:
            return queryset
        return queryset.filter(
            Q(file_number__icontains=value)
            | Q(trademark_name__icontains=value)
            | Q(applicant__name__icontains=value)
        )

    def filter_confidence(self, queryset: QuerySet[Exam], name: str, value: str) -> QuerySet[Exam]:
        """Rangos de confianza de la IA: low<70; 70<=medium<=90; high>90; all sin filtro."""
        if value == "low":
            return queryset.filter(ai_confidence__lt=70)
        if value == "medium":
            return queryset.filter(ai_confidence__gte=70, ai_confidence__lte=90)
        if value == "high":
            return queryset.filter(ai_confidence__gt=90)
        return queryset


_ORDERING_MAP: dict[str, str] = {
    "filedAt": "filed_at",
    "updatedAt": "updated_at",
    "aiConfidence": "ai_confidence",
    "trademarkName": "trademark_name",
    "fileNumber": "file_number",
    "status": "status",
    "nizaClass": "niza_class",
}


def apply_ordering(queryset: QuerySet[Exam], ordering: str) -> QuerySet[Exam]:
    """Traduce `ordering` camelCase del contrato a campos del modelo.

    Acepta el prefijo '-' para orden descendente; ante un valor desconocido
    o vacío cae al orden por defecto ('-updated_at').
    """
    if not ordering:
        return queryset.order_by("-updated_at")
    descending = ordering.startswith("-")
    mapped = _ORDERING_MAP.get(ordering[1:] if descending else ordering)
    if mapped is None:
        return queryset.order_by("-updated_at")
    return queryset.order_by(f"-{mapped}" if descending else mapped)
