"""Vistas de feedback: registro (idempotente) y conteo pendiente."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.permissions import IsExaminerOrSupervisor
from apps.common.schema import ApiErrorSerializer
from apps.common.serializers import OkSerializer, PendingFeedbackCountSerializer
from apps.exams.selectors import visible_to
from apps.feedback.serializers import FeedbackInputSerializer
from apps.feedback.services import pending_feedback_count, submit_feedback


class FeedbackView(APIView):
    """POST /api/v1/exams/{exam_id}/feedback -> {ok: true}.

    Idempotente: exige Idempotency-Key; un doble submit por reintento de red
    responde replay y no contamina el aprendizaje activo con duplicados.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(
        request=FeedbackInputSerializer,
        responses={
            200: OkSerializer,
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "409 IDEMPOTENCY_CONFLICT: la misma Idempotency-Key fue usada "
                    "con un cuerpo distinto (o por otro usuario)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
    )
    @idempotent(scope="feedback", required=True)
    def post(self, request: Request, exam_id: str) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        serializer = FeedbackInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(submit_feedback(exam, serializer.validated_data, request.user, request))


class FeedbackPendingCountView(APIView):
    """GET /api/v1/exams/{exam_id}/feedback/count -> {pendingFeedbackCount}."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(responses=PendingFeedbackCountSerializer)
    def get(self, request: Request, exam_id: str) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        return Response({"pending_feedback_count": pending_feedback_count(exam)})
