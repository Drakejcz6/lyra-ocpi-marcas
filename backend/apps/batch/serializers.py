"""Serializers de batch (claves camelCase exactas del contrato BatchStatus)."""

from rest_framework import serializers

from apps.batch.models import MAX_ITEMS, BatchJob
from apps.batch.services import assert_batch_limits


class BatchCreateSerializer(serializers.Serializer):
    """Payload JSON de POST /batch: {exam_ids: [UUID, ...]}.

    Reglas:
    - No vacío y ≤ MAX_ITEMS (techo duro del contrato).
    - Dedupe silencioso preservando el orden de primera aparición.
    - El límite efectivo (BATCH_MAX_FILES, settings) se valida en
      `assert_batch_limits` DESPUÉS del dedupe.
    """

    exam_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
        max_length=MAX_ITEMS,
    )

    def validate_exam_ids(self, exam_ids: list) -> list:
        seen: set[str] = set()
        unique: list = []
        for exam_id in exam_ids:
            key = str(exam_id)
            if key in seen:
                continue
            seen.add(key)
            unique.append(exam_id)
        assert_batch_limits(item_count=len(unique))
        return unique


class BatchItemSerializer(serializers.Serializer):
    """Contrato `BatchItem`: resultado de un EXPEDIENTE dentro del lote.

    - `examId` es no nulo en el nuevo contrato (el expediente ya existía al
      crear el lote); se mantiene `allow_null` por tolerancia ante datos
      legacy residuales.
    - `examLabel` es el `file_number` denormalizado (antes `fileName`).
    """

    id = serializers.CharField()
    examId = serializers.CharField(source="exam_id", allow_null=True)
    examLabel = serializers.CharField(source="exam_label")
    applicantName = serializers.CharField(source="applicant_name")
    trademarkName = serializers.CharField(source="trademark_name", allow_blank=True)
    status = serializers.CharField()
    confidence = serializers.FloatField(allow_null=True)
    error = serializers.CharField(allow_null=True)


class BatchStatusSerializer(serializers.Serializer):
    """Contrato `BatchStatus`: estado global del lote con sus ítems."""

    id = serializers.CharField()
    total = serializers.IntegerField(source="total_items")
    processed = serializers.IntegerField(source="processed_items")
    failed = serializers.IntegerField(source="failed_items")
    status = serializers.CharField()
    createdAt = serializers.DateTimeField(source="created_at")
    items = BatchItemSerializer(source="results", many=True)


class BatchCreatedSerializer(serializers.Serializer):
    """Respuesta de POST /batch (renderer cameliza a {batchId})."""

    batch_id = serializers.CharField()


def serialize_batch(job: BatchJob) -> dict:
    """Helper de conveniencia: BatchStatus serializado para respuestas dict."""
    data: dict = BatchStatusSerializer(job).data
    return data