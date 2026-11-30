"""Vistas de la distintividad (contrato: DistinctivenessResult)."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApiError
from apps.common.permissions import IsExaminerOrSupervisor
from apps.distinctiveness.selectors import get_exam_or_404, get_for_exam
from apps.distinctiveness.serializers import DistinctivenessSerializer


@extend_schema(responses=DistinctivenessSerializer)
class ExamDistinctivenessView(APIView):
    """GET /api/v1/exams/{exam_id}/distinctiveness -> DistinctivenessResult."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    def get(self, request: Request, exam_id: Any) -> Response:
        exam = get_exam_or_404(exam_id, user=request.user)
        self.check_object_permissions(request, exam)
        instance = get_for_exam(exam)
        if instance is None:
            raise ApiError(
                "NOT_FOUND",
                "Evaluación de distintividad no disponible. Ejecute el análisis primero.",
                404,
            )
        return Response(DistinctivenessSerializer(instance).data)
