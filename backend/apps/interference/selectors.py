"""Selectores de lectura de interferencias."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db.models import QuerySet

from apps.common.exceptions import ApiError
from apps.interference.models import Interference

if TYPE_CHECKING:
    from apps.exams.models import Exam


def get_exam_or_404(exam_id: Any) -> Exam:
    """Resuelve el examen o lanza 404 con el formato del contrato."""
    from apps.exams.models import Exam  # import diferido: evita ciclos entre apps

    try:
        return Exam.objects.get(pk=exam_id)
    except Exam.DoesNotExist:
        raise ApiError("NOT_FOUND", "Examen no encontrado.", 404) from None


def for_exam(exam: Exam) -> QuerySet[Interference]:
    """Interferencias del examen ordenadas por puntuación descendente."""
    return Interference.objects.filter(exam=exam).order_by("-score")
