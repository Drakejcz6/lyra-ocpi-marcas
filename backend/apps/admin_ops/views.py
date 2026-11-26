"""Vistas de admin_ops: re-entrenamiento (ADMIN, idempotente) y monitoreo (SUPERVISOR+)."""

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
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
from apps.common.schema import ApiErrorSerializer
from apps.common.serializers import JobIdResponseSerializer


class RetrainView(APIView):
    """POST /admin/retrain -> {jobId}; encola el re-entrenamiento simulado.

    Idempotente con header opcional: un doble trigger con la misma clave
    devuelve el mismo jobId (replay) y nunca dos RetrainJob en paralelo.

    Throttling (hallazgo P2.1): scope `retrain` (2/h) — el re-entrenamiento es
    la operación más costosa del sistema (ocupa el worker y bloquea el flujo
    de feedback); el candado SETNX ya lo serializa, el throttle acota además
    el abuso/idempotencia-replay desde la capa HTTP.
    """

    permission_classes = [IsAuthenticated, IsAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "retrain"

    @extend_schema(
        request=RetrainInputSerializer,
        responses={
            200: JobIdResponseSerializer,
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "409 RETRAIN_IN_PROGRESS: ya existe un re-entrenamiento en "
                    "curso (candado global SETNX + restricción parcial en BD)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=False), replay_header_parameter()],
    )
    @idempotent(scope="retrain", required=False)
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Crea el job, encola la tarea Celery y devuelve su identificador."""
        reason = str(request.data.get("reason") or "")
        job, lock_token = create_retrain_job("MANUAL", reason)
        tasks.retrain_model.delay(str(job.pk), "MANUAL", lock_token)
        return Response({"job_id": str(job.pk)})


class MonitoringView(APIView):
    """GET /admin/monitoring -> MonitoringMetrics (calidad y drift del modelo)."""

    permission_classes = [IsAuthenticated, IsSupervisorOrAdmin]

    @extend_schema(responses=MonitoringMetricsSerializer)
    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Devuelve las métricas agregadas del sistema (sin paginar)."""
        return Response(build_monitoring_metrics())
