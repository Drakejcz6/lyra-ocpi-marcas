"""Modelos de la app niza: validación de clasificación de Niza."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class NizaValidation(UUIDModel, TimeStampedModel):
    """Resultado consolidado de la validación de Niza (OneToOne por examen).

    `items` es una lista de dicts con claves snake_case:
    {term, current_class, suggested_class, confidence, is_valid, observation}.
    """

    exam = models.OneToOneField(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="niza_validation",
        verbose_name="examen",
    )
    items = models.JSONField("términos evaluados", default=list, blank=True)
    overall_confidence = models.FloatField(
        "confianza global",
        default=0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    summary = models.TextField("resumen", blank=True, default="")

    class Meta:
        verbose_name = "validación de Niza"
        verbose_name_plural = "validaciones de Niza"

    def __str__(self) -> str:
        return f"Validación de Niza del examen {self.exam_id} ({self.overall_confidence:.0f}%)"
