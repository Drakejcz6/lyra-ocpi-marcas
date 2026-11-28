"""Modelos del procesamiento por lotes de solicitudes de marca.

Un BatchJob procesa hasta MAX_FILES documentos; el detalle por archivo vive en
`results` (lista JSON con el contrato BatchItem) para que el progreso sea
atómico por ítem y sobreviva reinicios del worker (idempotencia por estado).
"""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
# Techo duro del contrato: 10 archivos por lote (ListField.max_length del
# serializer). El límite EFECTIVO lo gobierna BATCH_MAX_FILES (settings,
# hallazgo P2.4) vía `assert_batch_limits`: solo puede ENDURECER este techo,
# nunca superarlo (subirlo exige revisar el contrato del frontend).
MAX_FILES = 10


class BatchState(models.TextChoices):
    """Estado global del lote (contrato BatchState del frontend)."""

    PENDING = "PENDING", "En cola"
    PROCESSING = "PROCESSING", "Procesando"
    COMPLETED = "COMPLETED", "Completado"
    # Hallazgo P2.4: éxitos y fallos mezclados (incluye timeout del lote, donde
    # los archivos no procesados quedan FAILED con detalle BATCH_TIMEOUT).
    # Aditivo para el frontend: BatchStatusSerializer declara `status` como
    # CharField, así que el schema OpenAPI y los tipos TS no cambian.
    PARTIAL = "PARTIAL", "Parcial"
    FAILED = "FAILED", "Fallido"


class BatchItemState(models.TextChoices):
    """Estado de cada archivo del lote (contrato BatchItemState)."""

    QUEUED = "QUEUED", "En cola"
    PROCESSING = "PROCESSING", "Procesando"
    DONE = "DONE", "Listo"
    FAILED = "FAILED", "Fallido"


class BatchJob(UUIDModel, TimeStampedModel):
    """Un lote de archivos que crea exámenes y dispara el análisis de cada uno."""

    status = models.CharField(
        "estado",
        max_length=16,
        choices=BatchState.choices,
        default=BatchState.PENDING,
        db_index=True,
    )
    total_files = models.PositiveIntegerField("total de archivos", default=0)
    processed_files = models.PositiveIntegerField("archivos procesados", default=0)
    failed_files = models.PositiveIntegerField("archivos fallidos", default=0)
    results = models.JSONField("resultados", default=list, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="batch_jobs",
        verbose_name="creado por",
    )
    finished_at = models.DateTimeField("finalizado", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Lote {str(self.pk)[:8]} ({self.status})"
