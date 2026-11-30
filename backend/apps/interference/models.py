"""Modelos de la app interference: interferencias detectadas por el motor."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class SimilarityType(models.TextChoices):
    """Tipos de similitud (enum `SimilarityType` del frontend)."""

    VISUAL = "VISUAL", "Visual"
    PHONETIC = "PHONETIC", "Fonética"
    SEMANTIC = "SEMANTIC", "Semántica"
    CONCEPTUAL = "CONCEPTUAL", "Conceptual"


class InterferenceSource(models.TextChoices):
    """Origen del registro interferente (enum `InterferenceSource` del frontend)."""

    NATIONAL = "NATIONAL", "Nacional"
    INTERNATIONAL = "INTERNATIONAL", "Internacional"


class Interference(UUIDModel, TimeStampedModel):
    """Candidato de interferencia persistido por `save_interferences`."""

    exam = models.ForeignKey(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="interferences",
        verbose_name="examen",
    )
    trademark_name = models.CharField("signo", max_length=255)
    holder = models.CharField("titular", max_length=255, blank=True, default="")
    niza_class = models.PositiveIntegerField("clase de Niza")
    similarity_types = models.JSONField("tipos de similitud", default=list, blank=True)
    score = models.FloatField(
        "puntuación",
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    # --- Scores individuales por enfoque (0-100) ---
    # Permiten que el frontend ordene cada pestaña (Fonéticas / Semánticas /
    # Visuales) por SU criterio, no por el score fusionado global.
    # Nullable: interferencias persistidas antes de esta migración no los
    # tienen; el frontend cae al `score` global como fallback (ver
    # interferences-tab.tsx::sortByFocus). `null` también significa "el
    # enfoque no aplicaba" (p. ej. ref sin imagen -> visual_score=None).
    visual_score = models.FloatField(
        "score visual",
        null=True,
        blank=True,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    phonetic_score = models.FloatField(
        "score fonético",
        null=True,
        blank=True,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    semantic_score = models.FloatField(
        "score semántico",
        null=True,
        blank=True,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    explanation = models.TextField("explicación")
    source = models.CharField(
        "origen",
        max_length=16,
        choices=InterferenceSource.choices,
        default=InterferenceSource.NATIONAL,
    )
    registration_number = models.CharField(
        "número de registro", max_length=64, blank=True, default=""
    )
    visual_similarity_url = models.CharField(
        "URL de similitud visual", max_length=500, blank=True, default=""
    )
    orden = models.PositiveIntegerField("orden", default=0)

    class Meta:
        verbose_name = "interferencia"
        verbose_name_plural = "interferencias"
        ordering = ["-score"]

    def __str__(self) -> str:
        return f"{self.trademark_name} ({self.score:.0f}/100)"

    @property
    def is_hard(self) -> bool:
        """Interferencia crítica: puntuación >= 80."""
        return self.score >= 80
