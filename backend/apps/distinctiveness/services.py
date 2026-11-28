"""Servicios de persistencia de la distintividad (consumidos por apps.exams.tasks)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from apps.ai_engine.interfaces import (
    DistinctivenessResult as DistinctivenessEvaluation,  # alias: evita colisión con el modelo
)
from apps.distinctiveness.models import DistinctivenessResult

if TYPE_CHECKING:
    from apps.exams.models import Exam


def save_distinctiveness(exam: Exam, result: DistinctivenessEvaluation) -> DistinctivenessResult:
    """Persiste (update_or_create, idempotente) la evaluación de distintividad."""
    instance, _ = DistinctivenessResult.objects.update_or_create(
        exam=exam,
        defaults={
            "level": result.level,
            "is_generic": result.is_generic,
            "is_descriptive": result.is_descriptive,
            "is_lacking": result.is_lacking,
            "confidence": result.confidence,
            "explanation": result.explanation or "",
            "normative_reference": result.normative_reference or "",
            "suggestions": list(result.suggestions or []),
        },
    )
    return instance
