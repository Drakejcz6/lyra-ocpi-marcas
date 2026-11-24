"""Vista del dashboard: GET /api/v1/dashboard/summary (solo orquesta HTTP)."""

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard.permissions import IsExaminerOrAbove
from apps.dashboard.serializers import (
    DashboardSummaryEnvelopeSerializer,
    DashboardSummarySerializer,
)
from apps.dashboard.services import get_dashboard_summary


class DashboardSummaryView(APIView):
    """GET /api/v1/dashboard/summary -> {data: DashboardSummary} (cache 60 s).

    Agregación server-side para alimentar el panel sin iterar expedientes:
    reemplaza las ~2 000 llamadas HTTP que exigía computar el dashboard en el
    cliente sobre 200 000 registros (RNF1/RNF03).
    """

    permission_classes = [IsAuthenticated, IsExaminerOrAbove]

    @extend_schema(
        summary="Resumen agregado del panel del examinador",
        description=(
            "Métricas agregadas en SQL sobre todos los expedientes (sin paginar): "
            "pendientes, en análisis, baja confianza (<70%), tiempo promedio de "
            "resolución, serie semanal (12 semanas ISO) y top 10 clases de Niza. "
            "Cache Redis de 60 s invalidada al cambiar el estado de un examen."
        ),
        responses={200: DashboardSummaryEnvelopeSerializer},
    )
    def get(self, request: Request) -> Response:
        serializer = DashboardSummarySerializer(get_dashboard_summary())
        return Response({"data": serializer.data})
