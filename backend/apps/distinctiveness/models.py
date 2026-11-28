"""Modelos de la app distinctiveness: evaluación de distintividad del signo."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class DistinctivenessLevel(models.TextChoices):
    """Nivel de distintividad (enum `DistinctivenessLevel` del frontend)."""

    HIGH = "HIGH", "Alta"
    MEDIUM = "MEDIUM", "Media"
    LOW = "LOW", "Baja"
    NONE = "NONE", "Nula"


class DistinctivenessResult(UUIDModel, TimeStampedModel):
    """Resultado de distintividad persistido por `save_distinctiveness`.

    El nombre coincide con la dataclass del motor (interfaces.DistinctivenessResult);
    en services.py se importa como `DistinctivenessEvaluation` para evitar colisión.
    """

    exam = models.OneToOneField(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="distinctiveness",
        verbose_name="examen",
    )
    level = models.CharField(
        "nivel",
        max_length=16,
        choices=DistinctivenessLevel.choices,
        default=DistinctivenessLevel.MEDIUM,
    )
    is_generic = models.BooleanField("genérico", default=False)
    is_descriptive = models.BooleanField("descriptivo", default=False)
    is_lacking = models.BooleanField("carente de distintividad", default=False)
    confidence = models.FloatField(
        "confianza",
        default=0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    explanation = models.TextField("explicación", blank=True, default="")
    normative_reference = models.TextField("referencia normativa", blank=True, default="")
    suggestions = models.JSONField("sugerencias", default=list, blank=True)

    class Meta:
        verbose_name = "resultado de distintividad"
        verbose_name_plural = "resultados de distintividad"

    def __str__(self) -> str:
        return f"Distinctividad {self.level} del examen {self.exam_id}"
