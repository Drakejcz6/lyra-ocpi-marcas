"""Serializadores transversales (jobs asíncronos)."""

from rest_framework import serializers

JOB_STATES = ("QUEUED", "RUNNING", "DONE", "FAILED")


class JobStatusSerializer(serializers.Serializer):
    """Contrato JobStatus del frontend (GET /api/v1/jobs/{jobId})."""

    job_id = serializers.CharField()
    status = serializers.ChoiceField(choices=list(JOB_STATES))
    progress = serializers.IntegerField(min_value=0, max_value=100)
    stage = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    result = serializers.JSONField(required=False, allow_null=True)
    error = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class OkSerializer(serializers.Serializer):
    """Respuesta genérica de éxito ({ok: true})."""

    ok = serializers.BooleanField()


class JobIdResponseSerializer(serializers.Serializer):
    """Respuesta de endpoints que devuelven un jobId (análisis, retrain)."""

    job_id = serializers.CharField()


class HealthSerializer(serializers.Serializer):
    """Respuesta del healthcheck público."""

    status = serializers.CharField()
    app = serializers.CharField()
    version = serializers.CharField()
    time = serializers.CharField()


class PendingFeedbackCountSerializer(serializers.Serializer):
    """Respuesta de GET /exams/{id}/feedback/count."""

    pending_feedback_count = serializers.IntegerField()
