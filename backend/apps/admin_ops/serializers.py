"""Serializers de admin_ops (histórico de re-entrenamientos; camelCase exacto)."""

from rest_framework import serializers

from apps.admin_ops.models import RetrainJob


class RetrainJobSerializer(serializers.Serializer):
    """Resumen de un job de re-entrenamiento para el histórico del ADMIN."""

    id = serializers.CharField()
    trigger = serializers.CharField()
    status = serializers.CharField()
    progress = serializers.IntegerField()
    reason = serializers.CharField()
    startedAt = serializers.DateTimeField(source="started_at", allow_null=True)
    finishedAt = serializers.DateTimeField(source="finished_at", allow_null=True)
    errorMessage = serializers.CharField(source="error_message")
    modelVersion = serializers.SerializerMethodField()

    def get_model_version(self, obj: RetrainJob) -> str | None:
        """Versión producida por el job o None si aún no hay."""
        return obj.model_version.version if obj.model_version else None


class RetrainInputSerializer(serializers.Serializer):
    """Cuerpo de POST /admin/retrain (razón opcional)."""

    reason = serializers.CharField(required=False, allow_blank=True, default="")


class MonitoringPointSerializer(serializers.Serializer):
    """Métricas por versión del modelo (contrato MonitoringPoint)."""

    version = serializers.CharField()
    precision = serializers.FloatField()
    recall = serializers.FloatField()
    f1 = serializers.FloatField()


class AcceptancePointSerializer(serializers.Serializer):
    """Tasa de aceptación mensual (contrato AcceptancePoint)."""

    month = serializers.CharField()
    rate = serializers.FloatField()


class DriftIndicatorSerializer(serializers.Serializer):
    """Indicador de deriva del modelo (contrato DriftIndicator)."""

    metric = serializers.CharField()
    value = serializers.FloatField()
    threshold = serializers.FloatField()
    unit = serializers.CharField()
    flagged = serializers.BooleanField()


class MonitoringMetricsSerializer(serializers.Serializer):
    """Contrato MonitoringMetrics completo (GET /admin/monitoring)."""

    byVersion = MonitoringPointSerializer(many=True)
    acceptanceRate = AcceptancePointSerializer(many=True)
    lowConfidenceCases = serializers.IntegerField()
    avgProcessingTimeDays = serializers.FloatField()
    interferencesPerExam = serializers.FloatField()
    drift = DriftIndicatorSerializer(many=True)
    generatedAt = serializers.CharField()
