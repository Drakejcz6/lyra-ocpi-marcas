"""Servicios de persistencia de la validación de Niza (consumidos por apps.exams.tasks)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from apps.ai_engine.interfaces import NizaValidationResult
from apps.niza.models import NizaValidation

if TYPE_CHECKING:
    from apps.exams.models import Exam


def save_niza_validation(exam: Exam, result: NizaValidationResult) -> NizaValidation:
    """Persiste (update_or_create, idempotente) la validación de Niza.

    Los `items` se almacenan como dicts con claves snake_case dentro del
    JSONField; el serializador los expone con claves camelCase exactas.
    """
    items = [
        {
            "term": item.term,
            "current_class": item.current_class,
            "suggested_class": item.suggested_class,
            "confidence": item.confidence,
            "is_valid": item.is_valid,
            "observation": item.observation or "",
        }
        for item in result.items
    ]
    instance, _ = NizaValidation.objects.update_or_create(
        exam=exam,
        defaults={
            "items": items,
            "overall_confidence": result.overall_confidence,
            "summary": result.summary or "",
        },
    )
    return instance
