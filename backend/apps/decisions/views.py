"""Vistas de decisiones: POST /exams/{id}/decision (idempotente)."""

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
from apps.common.serializers import OkSerializer
from apps.decisions.serializers import DecisionInputSerializer
from apps.decisions.services import submit_decision
from apps.exams.selectors import visible_to


class DecisionView(APIView):
    """POST /api/v1/exams/{exam_id}/decision -> {ok: true}.

    Idempotente: exige el header Idempotency-Key (UUID v4); un reintento con
    la misma clave y cuerpo devuelve la respuesta original (replay) y la misma
    clave con un cuerpo distinto devuelve 409 IDEMPOTENCY_CONFLICT.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(
        request=DecisionInputSerializer,
        responses={
            200: OkSerializer,
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "Conflictos de negocio: ANALYSIS_INCOMPLETE (falta interferencias, "
                    "Niza o distintividad), DECISION_ALREADY_TAKEN (ya existe decisión "
                    "para el examen) o IDEMPOTENCY_CONFLICT (misma Idempotency-Key con "
                    "cuerpo distinto)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
    )
    @idempotent(scope="decision", required=True)
    def post(self, request: Request, exam_id: str) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        serializer = DecisionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(submit_decision(exam, serializer.validated_data, request.user, request))
