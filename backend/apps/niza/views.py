"""Vistas de la validación de Niza (contrato: NizaValidation)."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApiError
from apps.niza.selectors import get_exam_or_404, get_for_exam
from apps.niza.serializers import NizaValidationSerializer


@extend_schema(responses=NizaValidationSerializer)
class ExamNizaValidationView(APIView):
    """GET /api/v1/exams/{exam_id}/niza-validation -> NizaValidation."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, exam_id: Any) -> Response:
        exam = get_exam_or_404(exam_id)
        instance = get_for_exam(exam)
        if instance is None:
            raise ApiError(
                "NOT_FOUND",
                "Análisis de Niza no disponible. Ejecute el análisis primero.",
                404,
            )
        return Response(NizaValidationSerializer(instance).data)
