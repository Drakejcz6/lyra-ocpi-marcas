"""Vistas de interferencias del examen (contrato: Interference[])."""

from drf_spectacular.utils import extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated

from apps.common.permissions import IsExaminerOrSupervisor
from apps.interference.models import Interference
from apps.interference.selectors import for_exam, get_exam_or_404
from apps.interference.serializers import InterferenceSerializer


@extend_schema(responses=InterferenceSerializer(many=True))
class ExamInterferenceListView(ListAPIView):
    """GET /api/v1/exams/{exam_id}/interferences -> Interference[] (orden -score).

    Sin paginación (el contrato espera un array puro). Si el examen aún no
    tiene análisis o el motor no halló interferencias, devuelve [] (estado
    vacío de UI, sin error).
    """

    serializer_class = InterferenceSerializer
    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    pagination_class = None
    queryset = Interference.objects.none()

    def get_queryset(self):  # type: ignore[no-untyped-def]
        exam = get_exam_or_404(self.kwargs["exam_id"], user=self.request.user)
        self.check_object_permissions(self.request, exam)
        return for_exam(exam)
