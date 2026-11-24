"""Serializers de batch (claves camelCase exactas del contrato BatchStatus)."""

from rest_framework import serializers

from apps.batch.models import BatchJob


class BatchItemSerializer(serializers.Serializer):
    """Contrato `BatchItem`: resultado de un archivo dentro del lote."""

    id = serializers.CharField()
    fileName = serializers.CharField(source="file_name")
    status = serializers.CharField()
    examId = serializers.CharField(source="exam_id", allow_null=True)
    confidence = serializers.FloatField(allow_null=True)
    error = serializers.CharField(allow_null=True)


class BatchStatusSerializer(serializers.Serializer):
    """Contrato `BatchStatus`: estado global del lote con sus ítems."""

    id = serializers.CharField()
    total = serializers.IntegerField(source="total_files")
    processed = serializers.IntegerField(source="processed_files")
    failed = serializers.IntegerField(source="failed_files")
    status = serializers.CharField()
    createdAt = serializers.DateTimeField(source="created_at")
    items = BatchItemSerializer(source="results", many=True)


class BatchCreatedSerializer(serializers.Serializer):
    """Respuesta de POST /batch (renderer cameliza a {batchId})."""

    batch_id = serializers.CharField()


def serialize_batch(job: BatchJob) -> dict:
    """Helper de conveniencia: BatchStatus serializado para respuestas dict."""
    return BatchStatusSerializer(job).data
