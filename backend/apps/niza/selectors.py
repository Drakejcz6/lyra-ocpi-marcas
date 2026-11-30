"""Selectores de lectura de la validación de Niza."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from apps.common.exam_access import get_exam_for_user
from apps.niza.models import NizaValidation

if TYPE_CHECKING:
    from apps.exams.models import Exam


def get_exam_or_404(exam_id: Any, *, user: Any = None) -> "Exam":
    """Resuelve el examen aplicando la política única (apps.common.exam_access).

    `user=None` mantiene el comportamiento antiguo (sin filtro) para usos
    internos sin request (tareas Celery, scripts, tests de servicios).
    Las vistas SIEMPRE deben pasar `user=request.user`.
    """
    if user is None:
        from apps.common.exceptions import ApiError
        from apps.exams.models import Exam

        try:
            return Exam.objects.get(pk=exam_id)
        except Exam.DoesNotExist:
            raise ApiError("NOT_FOUND", "Examen no encontrado.", 404) from None
    return get_exam_for_user(exam_id, user=user)


def get_for_exam(exam: "Exam") -> NizaValidation | None:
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
