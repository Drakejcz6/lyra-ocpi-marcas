"""Vistas de la validación de poder (contrato: PowerValidation)."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApiError
from apps.common.permissions import IsExaminerOrSupervisor
from apps.documents.selectors import get_exam_or_404, get_for_exam
from apps.documents.serializers import PowerValidationSerializer


@extend_schema(responses=PowerValidationSerializer)
class ExamPowerValidationView(APIView):
    """GET /api/v1/exams/{exam_id}/documents/power -> PowerValidation."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    def get(self, request: Request, exam_id: Any) -> Response:
        exam = get_exam_or_404(exam_id)
        instance = get_for_exam(exam)
        if instance is None:
            raise ApiError(
                "NOT_FOUND",
                "Validación de poder no disponible. Ejecute el análisis primero.",
                404,
            )
        return Response(PowerValidationSerializer(instance, context={"request": request}).data)
