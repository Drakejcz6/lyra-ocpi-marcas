"""Modelos del dominio de exámenes: expediente, partes, productos e historial."""

from typing import TYPE_CHECKING

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.fields import AESGCMEncryptedField
from apps.common.models import TimeStampedModel, UUIDModel

if TYPE_CHECKING:  # pragma: no cover
    from apps.exams.models import ExamStatusEvent


class ExamStatus(models.TextChoices):
    """Estados del ciclo de vida del examen (enum del frontend)."""

    PENDING = "PENDING", "Pendiente"
    QUEUED = "QUEUED", "En cola"
    IN_ANALYSIS = "IN_ANALYSIS", "En análisis"
    AI_COMPLETED = "AI_COMPLETED", "Análisis de IA completado"
    IN_REVIEW = "IN_REVIEW", "En revisión"
    APPROVED = "APPROVED", "Aprobada"
    REJECTED = "REJECTED", "Rechazada"
    OBSERVED = "OBSERVED", "Observada"


class SignType(models.TextChoices):
    """Tipos de signo admitidos (enum del frontend)."""

    WORD = "WORD", "Denominativa"
    FIGURATIVE = "FIGURATIVE", "Figurativa"
    MIXED = "MIXED", "Mixta"
    THREE_D = "THREE_D", "Tridimensional"
    SOUND = "SOUND", "Sonora"


class Applicant(UUIDModel, TimeStampedModel):
    """Solicitante de la marca (PII cifrada en reposo con AES-256-GCM)."""

    name = models.CharField("nombre o razón social", max_length=255)
    tax_id = AESGCMEncryptedField("NIT/RFC", max_length=512, blank=True, default="")
    address = models.CharField("domicilio", max_length=255, blank=True, default="")
    country = models.CharField("país", max_length=100, blank=True, default="")
    phone = models.CharField("teléfono", max_length=50, null=True, blank=True)
    email = models.CharField("correo", max_length=255, null=True, blank=True)

    class Meta:
        verbose_name = "solicitante"
        verbose_name_plural = "solicitantes"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Representative(UUIDModel, TimeStampedModel):
    """Apoderado/representante legal y datos del poder notarial."""

    name = models.CharField("nombre", max_length=255)
    document_id = AESGCMEncryptedField(
        "documento de identidad", max_length=512, blank=True, default=""
    )
    firm = models.CharField("firma o bufete", max_length=255, blank=True, default="")
    power_number = models.CharField("número de poder", max_length=100, blank=True, default="")
    power_date = models.DateField("fecha del poder", null=True, blank=True)

    class Meta:
        verbose_name = "representante"
        verbose_name_plural = "representantes"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ExamProduct(UUIDModel):
    """Producto/servicio reivindicado con su clase de Niza."""

    exam = models.ForeignKey(
        "exams.Exam",
        verbose_name="expediente",
        on_delete=models.CASCADE,
        related_name="products",
    )
    term = models.CharField("término", max_length=255)
    niza_class = models.PositiveIntegerField("clase de Niza")

    class Meta:
        verbose_name = "producto del examen"
        verbose_name_plural = "productos del examen"
        ordering = ["niza_class", "term"]

    def __str__(self) -> str:
        return f"{self.term} (Cl. {self.niza_class})"


class ExamStatusEvent(UUIDModel):
    """Entrada inmutable del historial de estados del examen."""

    exam = models.ForeignKey(
        "exams.Exam",
        verbose_name="expediente",
        on_delete=models.CASCADE,
        related_name="status_events",
    )
    status = models.CharField("estado", max_length=16, choices=ExamStatus.choices)
    timestamp = models.DateTimeField("fecha", auto_now_add=True)
    actor = models.CharField("actor (username)", max_length=150, blank=True, default="")
    note = models.CharField("nota", max_length=255, blank=True, default="")

    class Meta:
        verbose_name = "evento de estado"
        verbose_name_plural = "eventos de estado"
        ordering = ["timestamp"]

    def __str__(self) -> str:
        return f"{self.exam_id}:{self.status} @ {self.timestamp:%Y-%m-%d %H:%M}"


class Exam(UUIDModel, TimeStampedModel):
    """Expediente de examen sustantivo de una solicitud de marca."""

    file_number = models.CharField("número de expediente", max_length=64, unique=True)
    trademark_name = models.CharField("denominación de la marca", max_length=255)
    sign_type = models.CharField(
        "tipo de signo", max_length=16, choices=SignType.choices, default=SignType.WORD
    )
    sign_description = models.TextField("descripción del signo", blank=True, default="")
    sign_image = models.ImageField(
        "imagen del signo", null=True, blank=True, upload_to="signs/%Y/%m/"
    )
    applicant = models.ForeignKey(
        Applicant,
        verbose_name="solicitante",
        on_delete=models.PROTECT,
        related_name="exams",
    )
    representative = models.ForeignKey(
        Representative,
        verbose_name="representante",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exams",
    )
    niza_class = models.PositiveIntegerField("clase principal de Niza")
    status = models.CharField(
        "estado",
        max_length=16,
        choices=ExamStatus.choices,
        default=ExamStatus.PENDING,
        db_index=True,
    )
    notes = models.TextField("notas del examinador", null=True, blank=True)
    ai_confidence = models.FloatField("confianza de la IA", null=True, blank=True)
    requires_human_review = models.BooleanField("requiere revisión humana", default=False)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="asignado a",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_exams",
    )
    filed_at = models.DateField("fecha de presentación")
    last_analysis_at = models.DateTimeField("último análisis", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="creado por",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_exams",
    )

    class Meta:
        verbose_name = "examen de marca"
        verbose_name_plural = "exámenes de marcas"
        ordering = ["-updated_at"]
        constraints = [
            models.CheckConstraint(
                name="exam_ai_confidence_range",
                condition=Q(ai_confidence__isnull=True)
                | Q(ai_confidence__gte=0, ai_confidence__lte=100),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.file_number} - {self.trademark_name}"

    def add_status_event(self, status: str, actor: str = "", note: str = "") -> "ExamStatusEvent":
        """Registra una entrada del historial (actor = username o cadena vacía)."""
        event = ExamStatusEvent.objects.create(
            exam=self, status=status, actor=actor or "", note=note or ""
        )
        return event
