"""Modelos de la app niza: catálogo de ediciones, clases, términos y validación."""

from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


# ─────────────────────────────────────────────────────────────────────────────
# Catálogo Niza (versionado)
# ─────────────────────────────────────────────────────────────────────────────


class NiceEdition(UUIDModel, TimeStampedModel):
    """Edición anual de la lista de Niza publicada por la OMPI.

    Los exámenes se validan contra la edición vigente en el momento del
    análisis; nunca se sobreescribe, para poder reproducir dictámenes
    históricos.
    """

    year = models.PositiveSmallIntegerField("año", unique=True)
    effective_from = models.DateField("vigente desde")
    is_current = models.BooleanField("edición vigente", default=False)

    class Meta:
        verbose_name = "edición de Niza"
        verbose_name_plural = "ediciones de Niza"
        ordering = ("-year",)

    def __str__(self) -> str:
        return f"Niza {self.year}"


class NiceClass(UUIDModel, TimeStampedModel):
    """Clase de Niza (1–45) de una edición concreta."""

    edition = models.ForeignKey(
        NiceEdition,
        on_delete=models.CASCADE,
        related_name="classes",
        verbose_name="edición",
    )
    number = models.PositiveSmallIntegerField(
        "número de clase",
        validators=[MinValueValidator(1), MaxValueValidator(45)],
    )
    heading = models.TextField("encabezado oficial", blank=True, default="")

    class Meta:
        verbose_name = "clase de Niza"
        verbose_name_plural = "clases de Niza"
        ordering = ("number",)
        constraints = [
            models.UniqueConstraint(
                fields=("edition", "number"),
                name="uniq_niceclass_edition_number",
            ),
        ]

    def __str__(self) -> str:
        return f"Clase {self.number} (Niza {self.edition.year})"


class NiceTerm(UUIDModel, TimeStampedModel):
    """Término individual (o variante) de la lista de Niza.

    Para un término crudo como 'cianuros [prusiatos] / prusiatos' se generan
    varias filas `NiceTerm`, todas con el mismo `term_raw` y `nice_class`,
    pero con `term_normalized` distinto (una por variante). Así la búsqueda
    por nombre normalizado devuelve todas las variantes oficiales.
    """

    edition = models.ForeignKey(
        NiceEdition,
        on_delete=models.CASCADE,
        related_name="terms",
        verbose_name="edición",
    )
    nice_class = models.ForeignKey(
        NiceClass,
        on_delete=models.CASCADE,
        related_name="terms",
        verbose_name="clase",
    )
    term_raw = models.TextField("término original")
    term_normalized = models.TextField("término normalizado", db_index=True)

    class Meta:
        verbose_name = "término de Niza"
        verbose_name_plural = "términos de Niza"
        ordering = ("nice_class__number", "term_normalized")
        indexes = [
            models.Index(fields=["edition", "term_normalized"]),
        ]

    def __str__(self) -> str:
        return f"{self.term_raw[:60]} (Cl. {self.nice_class.number})"


# ─────────────────────────────────────────────────────────────────────────────
# Resultado de la validación
# ─────────────────────────────────────────────────────────────────────────────


class NizaValidationStatus(models.TextChoices):
    PENDING = "pending", "Pendiente"
    AI_COMPLETED = "ai_completed", "IA completada"
    HUMAN_REVIEW = "human_review", "En revisión humana"
    APPROVED = "approved", "Aprobada"
    REJECTED = "rejected", "Rechazada"


class NizaValidation(UUIDModel, TimeStampedModel):
    """Cabecera del dictamen de Niza. Versionada: un examen tiene N corridas."""

    exam = models.ForeignKey(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="niza_validations",
        verbose_name="examen",
    )
    edition = models.ForeignKey(
        NiceEdition,
        on_delete=models.PROTECT,
        related_name="validations",
        verbose_name="edición de Niza",
    )
    run_number = models.PositiveIntegerField("número de corrida", default=1)
    status = models.CharField(
        "estado",
        max_length=20,
        choices=NizaValidationStatus.choices,
        default=NizaValidationStatus.PENDING,
    )
    overall_confidence = models.FloatField(
        "confianza global",
        default=0.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
    )
    summary = models.TextField("resumen", blank=True, default="")

    # Trazabilidad de la IA / motor
    model_name = models.CharField("modelo IA", max_length=80, blank=True, default="")
    prompt_version = models.CharField("versión del prompt", max_length=40, blank=True, default="")

    # Revisión humana (human-in-the-loop)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="niza_validations_reviewed",
        verbose_name="revisado por",
    )
    reviewed_at = models.DateTimeField("revisado el", null=True, blank=True)

    class Meta:
        verbose_name = "validación de Niza"
        verbose_name_plural = "validaciones de Niza"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("exam", "run_number"),
                name="uniq_niza_validation_exam_run",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"Validación #{self.run_number} del examen {self.exam_id} "
            f"(Niza {self.edition.year}, {self.overall_confidence * 100:.0f}%)"
        )


class NizaValidationItem(UUIDModel, TimeStampedModel):
    """Línea a línea del dictamen: término evaluado contra el catálogo Niza."""

    class MatchType(models.TextChoices):
        EXACT = "exact", "Exacto"
        EXACT_VARIANT = "exact_variant", "Variante exacta"
        FUZZY = "fuzzy", "Difuso"
        SEMANTIC = "semantic", "Semántico"
        NONE = "none", "Sin coincidencia"

    validation = models.ForeignKey(
        NizaValidation,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="validación",
    )
    exam_product = models.ForeignKey(
        "exams.ExamProduct",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="niza_validation_items",
        verbose_name="producto del examen",
    )
    term = models.TextField("término evaluado")
    current_class = models.PositiveSmallIntegerField(
        "clase actual",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(45)],
    )
    suggested_class = models.PositiveSmallIntegerField(
        "clase sugerida",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(45)],
    )
    match_type = models.CharField(
        "tipo de coincidencia",
        max_length=20,
        choices=MatchType.choices,
        default=MatchType.NONE,
    )
    confidence = models.FloatField(
        "confianza",
        default=0.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(1.0)],
    )
    is_valid = models.BooleanField("válido", default=False)
    observation = models.TextField("observación", blank=True, default="")

    # Override humano (corrección del examinador; auditable y consultable)
    human_suggested_class = models.PositiveSmallIntegerField(
        "clase corregida por humano",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(45)],
    )
    human_observation = models.TextField("observación humana", blank=True, default="")

    class Meta:
        verbose_name = "ítem de validación de Niza"
        verbose_name_plural = "ítems de validación de Niza"
        ordering = ("created_at",)
        indexes = [
            models.Index(fields=("validation", "suggested_class")),
            models.Index(fields=("validation", "is_valid")),
        ]

    def __str__(self) -> str:
        return f"{self.term[:50]} → clase {self.effective_class} ({self.confidence * 100:.0f}%)"

    @property
    def effective_class(self) -> int | None:
        """Clase final: prioriza la corrección humana sobre la sugerencia de la IA."""
        if self.human_suggested_class is not None:
            return self.human_suggested_class
        return self.suggested_class

    @property
    def has_human_override(self) -> bool:
        """True si el examinador corrigió la sugerencia de la IA."""
        return self.human_suggested_class is not None
