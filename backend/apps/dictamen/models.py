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


class RevisionOrigin(models.TextChoices):
    """Origen de una versión archivada del borrador (historial P2.11)."""

    IA = "IA", "Generada por IA"
    HUMANO = "HUMANO", "Editada por humano"


class DraftDictamen(UUIDModel, TimeStampedModel):
    """Borrador de dictamen del examen (uno por examen, versionado).

    Cada regeneración o edición humana incrementa `version`; toda edición
    humana marca `generated_by=HUMANO` y registra `edited_at`/`edited_by`
    (auditoría). El contenido de cada versión queda archivado e inmutable en
    `DraftDictamenRevision` (historial, hallazgo P2.11).

    Ciclo de vida (hallazgo P2.11): al registrar una decisión terminal
    (ACCEPT/REJECT) el borrador se CONGELA (`is_frozen=True`, servicio
    `freeze_draft_for_decision`); un borrador congelado o un examen decidido
    no admite PATCH ni regeneración (409 DRAFT_LOCKED) para preservar la
    integridad legal del dictamen emitido.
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
    # Congelamiento por decisión terminal (hallazgo P2.11): True desde el
    # instante en que el examen se APPROVED/REJECTED. Campo ADDITIVO del
    # contrato (isFrozen): el frontend puede usarlo para deshabilitar edición.
    is_frozen = models.BooleanField("congelado", default=False, editable=False, db_index=True)
    pdf = models.FileField("PDF", null=True, blank=True, upload_to="dictamenes/%Y/%m/")

    class Meta:
        verbose_name = "borrador de dictamen"
        verbose_name_plural = "borradores de dictamen"
        ordering = ["-generated_at"]

    def __str__(self) -> str:
        return f"Dictamen v{self.version} ({self.recommendation}) " f"del examen {self.exam_id}"


class DraftDictamenRevision(UUIDModel, TimeStampedModel):
    """Snapshot INMUTABLE de una versión del borrador (historial, P2.11).

    Cada versión que existió (v1 IA, v2..vN humanas) queda archivada aquí:
    el borrador vivo (`DraftDictamen`) siempre refleja la versión actual y la
    tabla de revisiones conserva el contenido EXACTO de las anteriores para
    la trazabilidad legal del dictamen emitido (qué se vio y cuándo). La
    restricción UNIQUE (exam, version) impide historial duplicado y hace
    idempotente el archivado; NO se exponen endpoints REST (cambio aditivo
    interno: consulta via Django admin).
    """

    exam = models.ForeignKey(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="draft_revisions",
        verbose_name="examen",
    )
    version = models.PositiveIntegerField("versión")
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
    origin = models.CharField(
        "origen", max_length=16, choices=RevisionOrigin.choices, default=RevisionOrigin.IA
    )
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dictamen_revisions",
        verbose_name="editada por",
    )

    class Meta:
        verbose_name = "revisión de dictamen"
        verbose_name_plural = "revisiones de dictamen"
        ordering = ["exam", "version"]
        constraints = [
            models.UniqueConstraint(
                fields=["exam", "version"], name="unique_draft_revision_per_version"
            )
        ]

    def __str__(self) -> str:
        return f"Revisión v{self.version} ({self.origin}) del examen {self.exam_id}"
