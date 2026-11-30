"""Vistas del dictamen: generar (POST), editar (PATCH) y exportar PDF (GET)."""

from typing import Any

from django.http import HttpResponse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApiError
from apps.common.permissions import IsExaminerOrSupervisor
from apps.dictamen.models import DraftDictamen
from apps.dictamen.selectors import get_exam_or_404
from apps.dictamen.serializers import DraftDictamenSerializer, DraftUpdateInputSerializer
from apps.dictamen.services import export_pdf, generate_draft, update_draft


class GenerateDraftView(APIView):
    """POST /api/v1/exams/{exam_id}/draft -> DraftDictamen (201)."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(
        request=None,
        responses={201: DraftDictamenSerializer},
    )
    def post(self, request: Request, exam_id: Any) -> Response:
        exam = get_exam_or_404(exam_id)
        draft = generate_draft(exam, request.user, request)
        return Response(DraftDictamenSerializer(draft).data, status=status.HTTP_201_CREATED)


class UpdateDraftView(APIView):
    """PATCH /api/v1/exams/{exam_id}/draft -> DraftDictamen (200)."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(request=DraftUpdateInputSerializer, responses=DraftDictamenSerializer)
    def patch(self, request: Request, exam_id: Any) -> Response:
        exam = get_exam_or_404(exam_id)
        serializer = DraftUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = update_draft(exam, serializer.validated_data, request.user, request)
        return Response(DraftDictamenSerializer(draft).data, status=status.HTTP_200_OK)


class ExamDraftView(GenerateDraftView, UpdateDraftView):
    """Ruta compartida /draft: POST genera, PATCH edita, GET consulta.

    Django resuelve por patrón de URL sin distinguir métodos HTTP, por lo que
    los tres métodos conviven en una única vista para la misma ruta.
    """

    @extend_schema(request=None, responses={201: DraftDictamenSerializer})  # noqa: D102
    def post(self, request: Request, exam_id: Any) -> Response:  # noqa: D102
        return super().post(request, exam_id)

    @extend_schema(request=DraftUpdateInputSerializer, responses=DraftDictamenSerializer)
    def patch(self, request: Request, exam_id: Any) -> Response:  # noqa: D102
        return super().patch(request, exam_id)

    @extend_schema(responses={200: DraftDictamenSerializer, 404: None})
    def get(self, request: Request, exam_id: Any) -> Response:  # noqa: D102
        exam = get_exam_or_404(exam_id)
        try:
            draft = DraftDictamen.objects.get(exam=exam)
        except DraftDictamen.DoesNotExist:
            raise ApiError(
                "NOT_FOUND", "No existe borrador. Genere el dictamen primero.", 404
            ) from None
        return Response(DraftDictamenSerializer(draft).data, status=status.HTTP_200_OK)


class DraftPdfView(APIView):
    """GET /api/v1/exams/{exam_id}/draft/pdf -> application/pdf (adjunto)."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    def get(self, request: Request, exam_id: Any) -> HttpResponse:
        exam = get_exam_or_404(exam_id)
        pdf_bytes, filename = export_pdf(exam)
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
