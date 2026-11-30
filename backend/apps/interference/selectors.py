"""Selectores de lectura de interferencias."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from apps.common.exam_access import get_exam_for_user
from apps.interference.models import Interference

if TYPE_CHECKING:
    from apps.exams.models import Exam


def get_exam_or_404(exam_id: Any, *, user: Any = None) -> "Exam":
    """Resuelve el examen aplicando la política única (apps.common.exam_access)."""
    if user is None:
        from apps.common.exceptions import ApiError
        from apps.exams.models import Exam

        try:
            return Exam.objects.get(pk=exam_id)
        except Exam.DoesNotExist:
            raise ApiError("NOT_FOUND", "Examen no encontrado.", 404) from None
    return get_exam_for_user(exam_id, user=user)


def for_exam(exam: "Exam"):
    """Interferencias del examen ordenadas por score descendente."""
    return Interference.objects.filter(exam=exam).order_by("-score")
