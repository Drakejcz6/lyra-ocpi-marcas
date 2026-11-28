"""Modelo de feedback con snapshots IA/humano para el re-entrenamiento (regla 7)."""

from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel


class DecisionType(models.TextChoices):
    """Tipos de decisión del payload de feedback (minúsculas, contrato TS)."""

    ACCEPT = "accept", "Aceptada"
    CORRECT = "correct", "Corregida"
    REJECT = "reject", "Rechazada"


class Feedback(UUIDModel, TimeStampedModel):
    """Feedback del examinador asociado a la última decisión sobre un examen.

    Los snapshots `ai_output_snapshot`/`human_decision_snapshot` quedan
    congelados para el batch de entrenamiento; `used_in_training` evita
    duplicados cuando la regla 3 dispara el re-entrenamiento.
    """

    exam = models.ForeignKey(
        "exams.Exam",
        verbose_name="expediente",
        on_delete=models.CASCADE,
        related_name="feedback",
    )
    decision = models.OneToOneField(
        "decisions.Decision",
        verbose_name="decisión asociada",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="feedback",
    )
    decision_type = models.CharField(
        "tipo de decisión", max_length=16, choices=DecisionType.choices, db_index=True
    )
    justification = models.TextField("justificación", blank=True, default="")
    ai_output_snapshot = models.JSONField("snapshot salida IA", default=dict, blank=True)
    human_decision_snapshot = models.JSONField("snapshot decisión humana", default=dict, blank=True)
    used_in_training = models.BooleanField("usado en entrenamiento", default=False, db_index=True)
    training_batch_id = models.UUIDField("lote de entrenamiento", null=True, blank=True)
    # Retención (hallazgo P2.5): marca de anonimización. El feedback consumido
    # por el entrenamiento que sale de la ventana RETENTION_FEEDBACK_DAYS se
    # anonimiza (justification -> "[purged]") y NUNCA se borra: se preservan
    # los agregados y la trazabilidad del entrenamiento con minimización de
    # datos personales. Índice para el barrido idempotente de la purga.
    anonymized_at = models.DateTimeField(
        "anonimizado", null=True, blank=True, editable=False, db_index=True
    )

    class Meta:
        verbose_name = "feedback"
        verbose_name_plural = "feedbacks"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.exam_id} -> {self.decision_type}"
