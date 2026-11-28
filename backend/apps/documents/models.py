"""Modelos de la app documents: validación del poder notarial."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel
from apps.common.validators import validate_document_file


class PowerValidation(UUIDModel, TimeStampedModel):
    """Resultado del OCR/NLP del poder notarial (OneToOne por examen).

    JSONFields:
    - `fields`: dict snake_case {holder_name, representative_name,
      power_number, power_date, valid_until}.
    - `issues`: lista de dicts {field, message, severity}.
    - `bounding_boxes`: lista de dicts {field, label, x, y, width, height,
      confidence} en porcentajes (0-100) según el contrato del frontend.
    """

    exam = models.OneToOneField(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="power_validation",
        verbose_name="examen",
    )
    # Validación de magic bytes al cargar (hallazgo P2.3): cubre el admin de
    # Django y cualquier vía que pase por full_clean. La vía principal de
    # archivos es POST /batch (BatchUploadSerializer), que valida en la vista.
    document = models.FileField(
        "documento",
        null=True,
        blank=True,
        upload_to="poderes/%Y/%m/",
        validators=[validate_document_file],
    )
    document_name = models.CharField("nombre del documento", max_length=255, blank=True, default="")
    ocr_text = models.TextField("texto OCR", blank=True, default="")
    fields = models.JSONField("campos extraídos", default=dict, blank=True)
    issues = models.JSONField("incidencias", default=list, blank=True)
    bounding_boxes = models.JSONField("coordenadas OCR", default=list, blank=True)
    ocr_confidence = models.FloatField(
        "confianza OCR",
        default=0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )

    class Meta:
        verbose_name = "validación de poder"
        verbose_name_plural = "validaciones de poder"

    def __str__(self) -> str:
        return f"Poder del examen {self.exam_id} ({self.ocr_confidence:.0f}%)"

    @property
    def has_error(self) -> bool:
        """El poder presenta al menos una incidencia con severidad ERROR."""
        return any((issue or {}).get("severity") == "ERROR" for issue in (self.issues or []))

    @property
    def is_valid(self) -> bool:
        """El poder no presenta incidencias ERROR."""
        return not self.has_error
