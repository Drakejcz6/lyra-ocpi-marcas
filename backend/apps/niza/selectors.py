"""Selectores de lectura de la validación de Niza."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from apps.common.exceptions import ApiError
from apps.niza.models import NizaValidation
from apps.niza.permissions import EXAM_EXAMINER_FIELD, ROLE_EXAMINER, ROLE_SUPERVISOR

if TYPE_CHECKING:
    from apps.exams.models import Exam


def get_exam_or_404(exam_id: Any, *, user: Any = None) -> Exam:
    """Resuelve el examen o lanza 404 (filtra por rol, ver mensaje anterior)."""
    from apps.exams.models import Exam  # import diferido: evita ciclos entre apps

    qs = Exam.objects.all()
    if user is not None and getattr(user, "is_authenticated", False):
        role = getattr(user, "role", None)
        if role == ROLE_EXAMINER:
            qs = qs.filter(**{EXAM_EXAMINER_FIELD: user})
        elif role != ROLE_SUPERVISOR:
            qs = qs.none()

    try:
        return qs.get(pk=exam_id)
    except Exam.DoesNotExist:
        raise ApiError("NOT_FOUND", "Examen no encontrado.", 404) from None


def get_for_exam(exam: Exam) -> NizaValidation | None:
    """Última corrida (mayor `run_number`) del examen, o None.

    Prefetch de ítems y select_related de edición para que el serializer no
    dispare N+1 queries.
    """
    return (
        NizaValidation.objects.filter(exam=exam)
        .select_related("edition", "reviewed_by")
        .prefetch_related("items")
        .order_by("-run_number")
        .first()
    )
