"""Vistas de admin_ops: re-entrenamiento (ADMIN, idempotente) y monitoreo (SUPERVISOR+)."""

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_ops import tasks
from apps.admin_ops.serializers import (
    MonitoringMetricsSerializer,
    RetrainInputSerializer,
)
from apps.admin_ops.services import build_monitoring_metrics, create_retrain_job
from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.permissions import IsAdmin, IsSupervisorOrAdmin
from apps.common.serializers import JobIdResponseSerializer


class RetrainView(APIView):
    """POST /admin/retrain -> {jobId}; encola el re-entrenamiento simulado.

    Idempotente con header opcional: un doble trigger con la misma clave
    devuelve el mismo jobId (replay) y nunca dos RetrainJob en paralelo.
    """

    permission_classes = [IsAuthenticated, IsAdmin]

    @extend_schema(
        request=RetrainInputSerializer,
        responses={200: JobIdResponseSerializer},
        parameters=[idempotency_header_parameter(required=False), replay_header_parameter()],
    )
    @idempotent(scope="retrain", required=False)
    def post(self, request, *args, **kwargs) -> Response:
        """Crea el job, encola la tarea Celery y devuelve su identificador."""
        reason = str(request.data.get("reason") or "")
        job, lock_token = create_retrain_job("MANUAL", reason)
        tasks.retrain_model.delay(str(job.pk), "MANUAL", lock_token)
        return Response({"job_id": str(job.pk)})


class MonitoringView(APIView):
    """GET /admin/monitoring -> MonitoringMetrics (calidad y drift del modelo)."""

    permission_classes = [IsAuthenticated, IsSupervisorOrAdmin]

    @extend_schema(responses=MonitoringMetricsSerializer)
    def get(self, request, *args, **kwargs) -> Response:
        """Devuelve las métricas agregadas del sistema (sin paginar)."""
        return Response(build_monitoring_metrics())
