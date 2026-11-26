"""Serializers de batch (claves camelCase exactas del contrato BatchStatus)."""

from typing import Any

from rest_framework import serializers

from apps.batch.models import MAX_FILES, BatchJob
from apps.batch.services import assert_batch_limits
from apps.common.validators import validate_upload_file


class BatchUploadSerializer(serializers.Serializer):
    """Multipart de POST /batch: límites de lote (P2.4) + validación profunda (P2.3).

    Solo aplica a archivos REALES (`request.FILES`): la vía JSON
    {files: [names]} del pipeline stub no transporta bytes y conserva su
    validación por extensión y sus límites en la vista (misma frontera
    `assert_batch_limits`). Primero corren los rechazos BARATOS de lote
    (cantidad -> tamaño por archivo -> total, hallazgo P2.4) y después la
    validación profunda por archivo (`validate_upload_file`: magic bytes vía
    libmagic + coherencia extensión/MIME declarado + tamaño UPLOAD_MAX_MB);
    cualquier violación levanta ApiError 400 (VALIDATION con
    `details.reason` para los límites de lote; INVALID_FILE_TYPE o VALIDATION
    para el archivo), que preserva el envelope del contrato.
    """

    files = serializers.ListField(
        child=serializers.FileField(),
        allow_empty=False,
        # Techo duro del contrato (10): BATCH_MAX_FILES solo lo endurece.
        max_length=MAX_FILES,
    )

    def validate_files(self, files: list[Any]) -> list[Any]:
        """Límites de lote (P2.4) y luego magic bytes/tamaño por archivo (P2.3)."""
        assert_batch_limits(
            file_count=len(files),
            file_sizes=[int(uploaded_file.size or 0) for uploaded_file in files],
        )
        for uploaded_file in files:
            validate_upload_file(uploaded_file)
        return files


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
    data: dict = BatchStatusSerializer(job).data
    return data
