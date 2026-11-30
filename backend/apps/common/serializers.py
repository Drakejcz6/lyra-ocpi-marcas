"""Serializadores transversales (jobs asíncronos, health checks)."""

from rest_framework import serializers

from apps.common.services import HealthStatus

JOB_STATES = ("QUEUED", "RUNNING", "DONE", "FAILED")


class JobStatusSerializer(serializers.Serializer):
    """Contrato JobStatus del frontend (GET /api/v1/jobs/{jobId})."""

    job_id = serializers.CharField()
    status = serializers.ChoiceField(choices=list(JOB_STATES))
    progress = serializers.IntegerField(min_value=0, max_value=100)
    stage = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    result = serializers.JSONField(required=False, allow_null=True)
    error = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    # N41: el frontend usa `updatedAt` en el race guard del detalle del
    # examen (exam-detail-page.tsx) para descartar jobs viejos recuperados
    # de sessionStorage. Sin este campo, `jobUpdatedAt` era siempre
    # `undefined` y el race guard nunca disparaba. `source="updatedAt"`
    # porque el dict del job guarda la clave en camelCase (ver jobs.py).
    # djangorestframework-camel-case cameliza `updated_at` -> `updatedAt`
    # en la respuesta, que es lo que el contrato declara.
    updated_at = serializers.DateTimeField(
        source="updatedAt",
        required=False,
        allow_null=True,
    )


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


class HealthComponentSerializer(serializers.Serializer):
    """Componente evaluado por los health checks profundos (hallazgo P2.10)."""

    name = serializers.CharField(help_text="Componente: database | redis | celery.")
    status = serializers.ChoiceField(
        choices=HealthStatus.choices,
        help_text="ok: el componente responde; down: caído o sin configurar.",
    )
    latency_ms = serializers.FloatField(
        allow_null=True,
        required=False,
        help_text="Latencia de la sonda en ms (None si no se midió: componente caído).",
    )
    detail = serializers.CharField(
        allow_blank=True,
        required=False,
        help_text="Detalle operativo: motivo del fallo o información del componente.",
    )


class HealthFullSerializer(serializers.Serializer):
    """Respuesta de GET /health/full: agregado db + redis + celery (P2.10)."""

    status = serializers.ChoiceField(choices=HealthStatus.choices)
    app = serializers.CharField()
    version = serializers.CharField()
    time = serializers.CharField()
    components = HealthComponentSerializer(many=True)


class PendingFeedbackCountSerializer(serializers.Serializer):
    """Respuesta de GET /exams/{id}/feedback/count."""

    pending_feedback_count = serializers.IntegerField()
