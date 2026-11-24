"""Modelos del dictamen: borrador generado por IA y editado por humanos."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class GeneratedBy(models.TextChoices):
    """Origen de la última escritura del borrador."""

    IA = "IA", "Inteligencia artificial"
    HUMANO = "HUMANO", "Humano"


class Recommendation(models.TextChoices):
    """Recomendación del dictamen (enum `DictamenRecommendation` del frontend)."""

    APPROVE = "APPROVE", "Aprobar"
    REJECT = "REJECT", "Denegar"
    OBSERVE = "OBSERVE", "Observar"


class DraftDictamen(UUIDModel, TimeStampedModel):
    """Borrador de dictamen del examen (uno por examen, versionado).

    Cada regeneración incrementa `version`; toda edición humana marca
    `generated_by=HUMANO` y registra `edited_at`/`edited_by` (auditoría).
    """

    exam = models.OneToOneField(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="draft",
        verbose_name="examen",
    )
    conclusion = models.TextField("conclusión")
    legal_basis = models.JSONField("fundamentación legal", default=list, blank=True)
    analysis = models.TextField("análisis", blank=True, default="")
    recommendation = models.CharField(
        "recomendación",
        max_length=16,
        choices=Recommendation.choices,
        default=Recommendation.OBSERVE,
    )
    confidence = models.FloatField(
        "confianza",
        default=0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    version = models.PositiveIntegerField("versión", default=1)
    generated_by = models.CharField(
        "generado por",
        max_length=16,
        choices=GeneratedBy.choices,
        default=GeneratedBy.IA,
    )
    generated_at = models.DateTimeField("generado", auto_now_add=True)
    edited_at = models.DateTimeField("editado", null=True, blank=True)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="edited_dictamenes",
        verbose_name="editado por",
    )
    pdf = models.FileField("PDF", null=True, blank=True, upload_to="dictamenes/%Y/%m/")

    class Meta:
        verbose_name = "borrador de dictamen"
        verbose_name_plural = "borradores de dictamen"
        ordering = ["-generated_at"]

    def __str__(self) -> str:
        return f"Dictamen v{self.version} ({self.recommendation}) " f"del examen {self.exam_id}"
