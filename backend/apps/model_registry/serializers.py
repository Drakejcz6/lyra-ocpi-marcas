"""Serializers de model_registry (claves camelCase exactas del contrato)."""

from rest_framework import serializers

from apps.model_registry.models import ModelVersion


class ModelVersionSerializer(serializers.Serializer):
    """Contrato `ModelVersion` del frontend (id, version, trainedAt, metrics...)."""

    id = serializers.CharField()
    version = serializers.CharField()
    trainedAt = serializers.DateTimeField(source="trained_at")
    trainedBy = serializers.SerializerMethodField(method_name="get_trained_by")
    status = serializers.CharField()
    metrics = serializers.JSONField()
    notes = serializers.CharField()

    def get_trained_by(self, obj: ModelVersion) -> str:
        """Username del responsable o 'sistema' para entrenamientos automáticos."""
        user = obj.trained_by
        return user.username if user else "sistema"
