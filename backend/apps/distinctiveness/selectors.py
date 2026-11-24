"""Selectores de lectura de la distintividad."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from apps.common.exceptions import ApiError
from apps.distinctiveness.models import DistinctivenessResult

if TYPE_CHECKING:
    from apps.exams.models import Exam


def get_exam_or_404(exam_id: Any) -> Exam:
    """Resuelve el examen o lanza 404 con el formato del contrato."""
    from apps.exams.models import Exam  # import diferido: evita ciclos entre apps

    try:
        return Exam.objects.get(pk=exam_id)
    except Exam.DoesNotExist:
        raise ApiError("NOT_FOUND", "Examen no encontrado.", 404) from None


def get_for_exam(exam: Exam) -> DistinctivenessResult | None:
    """Evaluación de distintividad del examen o None si aún no se ha analizado."""
    return DistinctivenessResult.objects.filter(exam=exam).first()
