"""Servicios de la app documents: OCR/validación del poder (consumidos por apps.exams.tasks)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from apps.ai_engine.interfaces import AIEngine, PowerValidationResult, SignContext
from apps.documents.models import PowerValidation

if TYPE_CHECKING:
    from apps.exams.models import Exam


def run_power_validation(exam: Exam, engine: AIEngine, ctx: SignContext) -> PowerValidation:
    """Ejecuta `engine.ocr_power(ctx)` y persiste el resultado (idempotente).

    `document_url` NO se persiste: el serializador lo computa a partir del
    archivo almacenado en el FileField `document`.
    """
    result: PowerValidationResult = engine.ocr_power(ctx)
    fields_data = result.fields
    instance, _ = PowerValidation.objects.update_or_create(
        exam=exam,
        defaults={
            "document_name": result.document_name or "",
            "ocr_text": result.ocr_text or "",
            "fields": {
                "holder_name": fields_data.holder_name or "",
                "representative_name": fields_data.representative_name or "",
                "power_number": fields_data.power_number or "",
                "power_date": fields_data.power_date,
                "valid_until": fields_data.valid_until,
            },
            "issues": [
                {
                    "field": issue.field,
                    "message": issue.message,
                    "severity": issue.severity,
                }
                for issue in result.issues
            ],
            "bounding_boxes": [
                {
                    "field": box.field,
                    "label": box.label,
                    "x": box.x,
                    "y": box.y,
                    "width": box.width,
                    "height": box.height,
                    "confidence": box.confidence,
                }
                for box in result.bounding_boxes
            ],
            "ocr_confidence": result.ocr_confidence,
        },
    )
    return instance
