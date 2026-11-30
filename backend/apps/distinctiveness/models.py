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

    rev 7: añade la TRAZA DE DECISIÓN auditable producida por
    ``apps.ai_engine.distinctiveness_trace.build_trace``. Los tres campos son
    opcionales (vacíos por defecto) para compatibilidad hacia atrás con
    evaluaciones previas y con engines que aún no emiten traza: el frontend
    oculta las secciones si llegan vacías. Sin backfill necesario.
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

    # --- Traza de decisión (rev 7) ---
    reasoning_steps = models.JSONField(
        "pasos de razonamiento",
        default=list,
        blank=True,
        help_text=(
            "Traza estructurada de cómo se llegó a la decisión: lista de dicts "
            "con title/detail. La construye el builder determinista "
            "apps.ai_engine.distinctiveness_trace.build_trace; el último paso "
            "es siempre la decisión con su fundamento legal."
        ),
    )
    criteria = models.JSONField(
        "criterios evaluados",
        default=list,
        blank=True,
        help_text=(
            "Criterios con evidencia concreta: lista de dicts con "
            "key/label/impact/evidence/source (p. ej. término genérico "
            "detectado con el término citado y su fuente)."
        ),
    )
    model_version = models.CharField(
        "versión del motor de IA",
        max_length=64,
        blank=True,
        default="",
        help_text="Versión del motor/BETO que produjo esta evaluación.",
    )

    class Meta:
        verbose_name = "resultado de distintividad"
        verbose_name_plural = "resultados de distintividad"

    def __str__(self) -> str:
        return f"Distinctividad {self.level} del examen {self.exam_id}"


class DistinctivenessFeedbackType(models.TextChoices):
    """Tipo de feedback del examinador sobre la predicción de la IA.

    - ACCEPT:  el examinador confirma la predicción (señal POSITIVA).
    - CORRECT: el examinador corrige la predicción (señal NEGATIVA, hard example).
    - REJECT:  el examinador rechaza la predicción por completo (señal NEGATIVA).

    El peso de muestreo para el reentrenamiento de BETO sale de
    ``AI_FEEDBACK_NEGATIVE_WEIGHT`` (CORRECT/REJECT) y
    ``AI_FEEDBACK_POSITIVE_WEIGHT`` (ACCEPT), ver ``sampling_weight()``.
    """

    ACCEPT = "ACCEPT", "Aceptada (predicción correcta)"
    CORRECT = "CORRECT", "Corregida por el examinador"
    REJECT = "REJECT", "Rechazada (predicción incorrecta)"


class DistinctivenessFeedback(UUIDModel, TimeStampedModel):
    """Feedback del examinador para el ciclo de aprendizaje activo de BETO.

    Guarda un SNAPSHOT de la predicción en el momento del feedback
    (``predicted_*``) y la etiqueta corregida por el examinador
    (``corrected_*``). ``corrected_*`` es el ground truth para el
    reentrenamiento; ``predicted_*`` permite auditar y medir la evolución
    del modelo entre versiones.

    Se usa FK (no OneToOne) para conservar HISTORIAL: un mismo examen puede
    recibir varias correcciones (p. ej. si el examinador rectifica). El
    pipeline de entrenamiento toma siempre la MÁS RECIENTE por examen con
    ``DistinctivenessFeedback.latest_for(exam)``.
    """

    exam = models.ForeignKey(
        "exams.Exam",
        on_delete=models.CASCADE,
        related_name="distinctiveness_feedback",
        verbose_name="examen",
    )
    examiner = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="distinctiveness_feedback_given",
        verbose_name="examinador",
    )
    feedback_type = models.CharField(
        "tipo de feedback",
        max_length=16,
        choices=DistinctivenessFeedbackType.choices,
        db_index=True,
    )

    # --- Snapshot de la predicción (lo que dijo la IA en ese momento) ---
    predicted_level = models.CharField(
        "nivel predicho por la IA",
        max_length=16,
        choices=DistinctivenessLevel.choices,
    )
    predicted_is_generic = models.BooleanField("¿IA dijo genérico?", default=False)
    predicted_is_descriptive = models.BooleanField("¿IA dijo descriptivo?", default=False)

    # --- Ground truth (lo que dice el examinador) ---
    corrected_level = models.CharField(
        "nivel corregido por el examinador",
        max_length=16,
        choices=DistinctivenessLevel.choices,
    )
    corrected_is_generic = models.BooleanField("¿Examinador dice genérico?", default=False)
    corrected_is_descriptive = models.BooleanField("¿Examinador dice descriptivo?", default=False)

    # --- Metadatos de trazabilidad ---
    model_version = models.CharField(
        "versión del modelo de IA",
        max_length=64,
        blank=True,
        default="",
        help_text="Versión del motor/BETO que produjo la predicción original.",
    )
    note = models.TextField("nota del examinador", blank=True, default="")

    class Meta:
        verbose_name = "feedback de distintividad"
        verbose_name_plural = "feedbacks de distintividad"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["exam", "-created_at"],
                name="distinctfb_exam_created_idx",
            ),
            models.Index(
                fields=["feedback_type", "-created_at"],
                name="distinctfb_type_created_idx",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.exam_id}:{self.feedback_type} ({self.predicted_level}→{self.corrected_level})"
        )

    def clean(self) -> None:
        """Invariantes mínimas entre feedback_type y corrected_*."""
        from django.core.exceptions import ValidationError

        if self.feedback_type == DistinctivenessFeedbackType.ACCEPT:
            if (
                self.corrected_level != self.predicted_level
                or self.corrected_is_generic != self.predicted_is_generic
                or self.corrected_is_descriptive != self.predicted_is_descriptive
            ):
                raise ValidationError("En ACCEPT, corrected_* debe coincidir con predicted_*.")

    def sampling_weight(self) -> float:
        """Peso de muestreo para el reentrenamiento (configurable por settings)."""
        from django.conf import settings

        if self.feedback_type in (
            DistinctivenessFeedbackType.CORRECT,
            DistinctivenessFeedbackType.REJECT,
        ):
            return float(getattr(settings, "AI_FEEDBACK_NEGATIVE_WEIGHT", 3.0))
        return float(getattr(settings, "AI_FEEDBACK_POSITIVE_WEIGHT", 1.0))

    @classmethod
    def latest_for(cls, exam) -> "DistinctivenessFeedback | None":
        """Último feedback registrado para un examen (o None)."""
        return cls.objects.filter(exam=exam).order_by("-created_at").first()
