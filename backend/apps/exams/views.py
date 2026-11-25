"""Vistas de exámenes: lista, detalle y disparo del análisis de IA."""

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.pagination import DefaultPagination
from apps.common.schema import ApiErrorSerializer
from apps.common.serializers import JobIdResponseSerializer
from apps.exams import services
from apps.exams.models import Exam
from apps.exams.selectors import ExamFilter, apply_ordering, visible_to
from apps.exams.serializers import ExamDetailSerializer, ExamSummarySerializer


def _exam_queryset(user) -> QuerySet[Exam]:  # type: ignore[no-untyped-def]
    """Queryset base con joins de listado/detalle."""
    return (
        visible_to(user)
        .select_related("applicant", "representative", "assigned_to")
        .prefetch_related("products", "status_events")
    )


class ExamListView(ListAPIView):
    """GET /api/v1/exams -> Paginated<ExamSummary> con filtros del contrato."""

    serializer_class = ExamSummarySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination
    filter_backends = (DjangoFilterBackend,)
    filterset_class = ExamFilter

    def get_queryset(self) -> QuerySet[Exam]:
        queryset = _exam_queryset(self.request.user)
        return apply_ordering(queryset, self.request.query_params.get("ordering", ""))


class ExamDetailView(RetrieveAPIView):
    """GET /api/v1/exams/{id} -> ExamDetail (404 si no existe o no es visible)."""

    serializer_class = ExamDetailSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet[Exam]:
        return _exam_queryset(self.request.user)

    def get_object(self) -> Exam:
        exam = get_object_or_404(self.get_queryset(), pk=self.kwargs["exam_id"])
        return exam


@extend_schema(
    request=None,
    responses={
        200: JobIdResponseSerializer,
        409: OpenApiResponse(
            response=ApiErrorSerializer,
            description=(
                "409 ANALYSIS_IN_PROGRESS: ya existe un análisis en curso para el "
                "examen (candado lógico en Redis); espere a que el job termine."
            ),
        ),
    },
    parameters=[idempotency_header_parameter(required=False), replay_header_parameter()],
)
class StartAnalysisView(APIView):
    """POST /api/v1/exams/{id}/analysis -> {jobId} (job asíncrono del análisis).

    Idempotente con header opcional: si el cliente envía Idempotency-Key, un
    reintento idéntico devuelve el mismo jobId (X-Idempotent-Replay: true).
    """

    permission_classes = [IsAuthenticated]

    @idempotent(scope="analysis", required=False)
    def post(self, request: Request, exam_id: str) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        job_id = services.start_analysis(exam, request.user, request)
        return Response({"job_id": job_id}, status=status.HTTP_200_OK)
