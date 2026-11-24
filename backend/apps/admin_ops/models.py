"""Modelo del re-entrenamiento del modelo de IA (traza y progreso).

El estado visible en el frontend (/admin/retrain) proviene del job cache
(`apps.common.jobs`); RetrainJob conserva el histórico persistente.
"""

from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedModel, UUIDModel


class RetrainTrigger(models.TextChoices):
    """Origen del re-entrenamiento (Regla 3: automático cada 100 feedback)."""

    AUTO_100 = "AUTO_100", "Automático (100 feedback)"
    MANUAL = "MANUAL", "Manual"


class RetrainStatus(models.TextChoices):
    """Estados del job de re-entrenamiento (histórico persistente)."""

    PENDING = "PENDING", "En cola"
    RUNNING = "RUNNING", "Ejecutando"
    SUCCESS = "SUCCESS", "Exitoso"
    FAILED = "FAILED", "Fallido"
    ABORTED = "ABORTED", "Abortado"


class RetrainJob(UUIDModel, TimeStampedModel):
    """Un intento de re-entrenamiento con su progreso y resultado."""

    trigger = models.CharField(
        "origen", max_length=16, choices=RetrainTrigger.choices, default=RetrainTrigger.MANUAL
    )
    status = models.CharField(
        "estado",
        max_length=16,
        choices=RetrainStatus.choices,
        default=RetrainStatus.PENDING,
        db_index=True,
    )
    progress = models.PositiveIntegerField("progreso", default=0)
    reason = models.TextField("motivo", blank=True, default="")
    model_version = models.ForeignKey(
        "model_registry.ModelVersion",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="retrain_jobs",
        verbose_name="versión producida",
    )
    started_at = models.DateTimeField("iniciado", null=True, blank=True)
    finished_at = models.DateTimeField("finalizado", null=True, blank=True)
    error_message = models.TextField("error", blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # Regla dura de BD: nunca dos re-entrenamientos RUNNING a la vez
            # (hallazgo doble trigger). El candado Redis `retrain` es la primera
            # línea; esta restricción parcial es el backstop transaccional que
            # serializa la transición PENDING -> RUNNING entre workers.
            models.UniqueConstraint(
                fields=["status"],
                condition=Q(status=RetrainStatus.RUNNING),
                name="unique_retrainjob_single_running",
            ),
        ]

    def __str__(self) -> str:
        return f"Retrain {self.pk[:8]} ({self.trigger}/{self.status})"
