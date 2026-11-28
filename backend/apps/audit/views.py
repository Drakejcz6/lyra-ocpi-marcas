"""Vistas de auditoría (solo lectura; regla de negocio 6)."""

from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated

from apps.audit.models import AuditEvent
from apps.audit.selectors import for_admin, for_exam
from apps.audit.serializers import AuditEventSerializer
from apps.common.exceptions import ApiError
from apps.common.permissions import IsAdmin, IsExaminerOrSupervisor


class ExamAuditListView(ListAPIView):
    """GET /api/v1/exams/{id}/audit -> AuditEvent[] (sin paginar, contrato).

    Auditoría del examen: visible solo a EXAMINER y SUPERVISOR.
    """

    serializer_class = AuditEventSerializer
    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    pagination_class = None
    queryset = AuditEvent.objects.none()

    def get_queryset(self):  # type: ignore[no-untyped-def]
        exam_id = str(self.kwargs["exam_id"])
        from apps.exams.models import Exam

        if not Exam.objects.filter(pk=exam_id).exists():
            raise ApiError(code="NOT_FOUND", message="Examen no encontrado.", status_code=404)
        return for_exam(exam_id)


class AdminAuditLogListView(ListAPIView):
    """GET /api/v1/admin/audit-logs (paginado; solo ADMIN)."""

    serializer_class = AuditEventSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):  # type: ignore[no-untyped-def]
        params = self.request.query_params
        return for_admin(
            action=params.get("action", ""),
            resource_type=params.get("resourceType", ""),
        )
