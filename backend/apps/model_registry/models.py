"""Versiones del modelo de IA y su ciclo de vida ACTIVE/SHADOW/ARCHIVED.

Regla de negocio: solo puede existir UNA versión ACTIVE a la vez (restricción
parcial a nivel de base de datos). Las nuevas versiones nacen SHADOW y pasan a
ACTIVE mediante `services.activate_version` (o rollback manual del ADMIN).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedModel, UUIDModel


class VersionStatus(models.TextChoices):
    """Estados del ciclo de vida de una versión (contrato del frontend)."""

    ACTIVE = "ACTIVE", "Activa"
    SHADOW = "SHADOW", "En sombra"
    ARCHIVED = "ARCHIVED", "Archivada"


class ModelVersion(UUIDModel, TimeStampedModel):
    """Una versión entrenada del motor de IA con sus métricas simuladas."""

    version = models.CharField("versión", max_length=32, unique=True)
    trained_at = models.DateTimeField("entrenada", auto_now_add=True)
    trained_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trained_models",
        verbose_name="entrenada por",
    )
    status = models.CharField(
        "estado",
        max_length=16,
        choices=VersionStatus.choices,
        default=VersionStatus.SHADOW,
        db_index=True,
    )
    metrics = models.JSONField(
        "métricas", default=dict, blank=True, help_text="{precision, recall, f1, accuracy}"
    )
    notes = models.TextField("notas", blank=True, default="")
    rollback_reason = models.TextField("motivo de archivado", blank=True, default="")

    class Meta:
        ordering = ["-trained_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["status"],
                condition=Q(status="ACTIVE"),
                name="unique_active_model_version",
            )
        ]

    def __str__(self) -> str:
        return f"{self.version} ({self.status})"
