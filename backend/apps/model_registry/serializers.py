"""Serializers de model_registry (claves camelCase exactas del contrato)."""

from rest_framework import serializers

from apps.model_registry.models import ModelVersion, VersionStatus


class ModelVersionSerializer(serializers.Serializer):
    """Contrato `ModelVersion` del frontend (id, version, trainedAt, metrics...).

    `status` es ChoiceField sobre `VersionStatus` (hallazgo P2.7): el schema
    OpenAPI declara el enum `ModelVersionStatusEnum` (ACTIVE|SHADOW|ARCHIVED)
    en lugar de un string libre, y el frontend (tipo TS `ModelVersionStatus`
    + badges del panel admin) recibe EXACTAMENTE los tres valores del ciclo
    de vida. Los valores en runtime no cambian: cambio aditivo/restrictivo
    del contrato, sin romper consumidores.
    """

    id = serializers.CharField()
    version = serializers.CharField()
    trainedAt = serializers.DateTimeField(source="trained_at")
    trainedBy = serializers.SerializerMethodField(method_name="get_trained_by")
    status = serializers.ChoiceField(choices=VersionStatus.choices)
    metrics = serializers.JSONField()
    notes = serializers.CharField()

    def get_trained_by(self, obj: ModelVersion) -> str:
        """Username del responsable o 'sistema' para entrenamientos automáticos."""
        user = obj.trained_by
        return user.username if user else "sistema"
