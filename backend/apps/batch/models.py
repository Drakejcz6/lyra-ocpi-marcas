"""Modelos del procesamiento por lotes de solicitudes de marca.

Un BatchJob agrupa hasta MAX_ITEMS expedientes EXISTENTES (no archivos) y
dispara el análisis de IA de cada uno. El detalle por expediente vive en
`results` (lista JSON con el contrato BatchItem) para que el progreso sea
atómico por ítem y sobreviva reinicios del worker (idempotencia por estado).

Los contadores se llaman `*_items` en el modelo porque la migración 0002
renombró las columnas en BD (total_items / processed_items / failed_items)
y su semántica es de ÍTEMS (= expedientes), no de ficheros. El nombre del
modelo DEBE coincidir con el nombre real de la columna: fue precisamente
mantener `*_files` en el modelo mientras la BD y los servicios hablaban de
`*_items` lo que provocó que el ORM emitiera SQL inválido.

Si en algún momento un consumidor externo necesita el alias histórico
`*_files`, se expone en el SERIALIZER
(`total_files = IntegerField(source="total_items")`), nunca aquí.
"""

from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel, UUIDModel

# Techo duro del contrato: 10 expedientes por lote. El límite EFECTIVO lo
# gobierna BATCH_MAX_FILES (settings) vía `assert_batch_limits`: solo puede
# ENDURECER este techo, nunca superarlo.
MAX_ITEMS = 10
# Alias legacy: código externo (tests, schemas.ts) aún importa MAX_FILES.
MAX_FILES = MAX_ITEMS


class BatchState(models.TextChoices):
    """Estado global del lote (contrato BatchState del frontend)."""

    PENDING = "PENDING", "En cola"
    PROCESSING = "PROCESSING", "Procesando"
    COMPLETED = "COMPLETED", "Completado"
    # Éxitos y fallos mezclados (incluye timeout del lote, donde los ítems no
    # procesados quedan FAILED con detalle BATCH_TIMEOUT).
    PARTIAL = "PARTIAL", "Parcial"
    FAILED = "FAILED", "Fallido"


class BatchItemState(models.TextChoices):
    """Estado de cada EXPEDIENTE del lote (contrato BatchItemState)."""

    QUEUED = "QUEUED", "En cola"
    PROCESSING = "PROCESSING", "Procesando"
    DONE = "DONE", "Listo"
    FAILED = "FAILED", "Fallido"


class BatchJob(UUIDModel, TimeStampedModel):
    """Un lote de expedientes existentes que dispara el análisis de cada uno."""

    status = models.CharField(
        "estado",
        max_length=16,
        choices=BatchState.choices,
        default=BatchState.PENDING,
        db_index=True,
    )
    total_items = models.PositiveIntegerField("total de ítems", default=0)
    processed_items = models.PositiveIntegerField("ítems procesados", default=0)
    failed_items = models.PositiveIntegerField("ítems fallidos", default=0)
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