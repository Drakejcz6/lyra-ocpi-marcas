"""Modelo de decisión humana con trazabilidad completa (reglas de negocio 2/9/10)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Length

from apps.common.models import UUIDModel

# El transform `length` solo viene registrado para CharField; el CheckConstraint
# de justificación mínima lo necesita sobre un TextField.
TextField = models.TextField
TextField.register_lookup(Length, "length")


class DecisionType(models.TextChoices):
    """Tipos de decisión del examinador (valores del enum del frontend)."""

    ACCEPT = "ACCEPT", "Aprobada"
    CORRECT = "CORRECT", "Corregida"
    REJECT = "REJECT", "Rechazada"


class Decision(UUIDModel):
    """Decisión emitida por un examinador con snapshot del output de la IA."""

    exam = models.ForeignKey(
        "exams.Exam",
        verbose_name="expediente",
        on_delete=models.CASCADE,
        related_name="decisions",
    )
    decision = models.CharField(
        "decisión", max_length=16, choices=DecisionType.choices, db_index=True
    )
    justification = models.TextField("justificación", blank=True, default="")
    corrected_data = models.JSONField("datos corregidos", null=True, blank=True)
    ai_output = models.JSONField("salida de la IA", default=dict, blank=True)
    human_decision = models.JSONField("decisión humana", null=True, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="usuario",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decisions_made",
    )
    timestamp = models.DateTimeField("fecha", auto_now_add=True, db_index=True)
    ip_address = models.GenericIPAddressField("IP", null=True, blank=True)
    user_agent = models.TextField("user agent", blank=True, default="")

    class Meta:
        verbose_name = "decisión"
        verbose_name_plural = "decisiones"
        ordering = ["-timestamp"]
        constraints = [
            models.CheckConstraint(
                name="decision_justification_min_length",
                condition=~Q(decision__in=[DecisionType.CORRECT, DecisionType.REJECT])
                | Q(justification__length__gte=20),
            ),
            # Un examen admite UNA sola decisión: dos examinadores simultáneos
            # nunca pueden generar dos Decisiones (hallazgo de lost updates).
            # El service traduce IntegrityError -> 409 DECISION_ALREADY_TAKEN.
            models.UniqueConstraint(
                fields=["exam"],
                name="unique_decision_per_exam",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.exam_id} -> {self.decision} @ {self.timestamp:%Y-%m-%d %H:%M}"
