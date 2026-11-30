"""Vistas de exámenes: lista, detalle, análisis de IA y documentos del expediente."""

import hashlib
import logging
import uuid

from django.db.models import QuerySet
from django.http import FileResponse, HttpResponse, HttpResponseBase
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import ApiError
from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.pagination import DefaultPagination
from apps.common.pdf_render import render_html_to_pdf
from apps.common.permissions import IsExaminerOrSupervisor
from apps.common.schema import ApiErrorSerializer
from apps.common.serializers import JobIdResponseSerializer
from apps.common.validators import validate_upload_file
from apps.documents.selectors import get_exam_or_404
from apps.exams import services
from apps.exams.models import Exam, ExamDocument, ExamDocumentType
from apps.exams.selectors import ExamFilter, apply_ordering, visible_to
from apps.exams.serializers import (
    ExamDetailSerializer,
    ExamDocumentFileInfoSerializer,
    ExamDocumentItemSerializer,
    ExamDocumentJsonResponseSerializer,
    ExamDocumentListResponseSerializer,
    ExamDocumentPowerMetadataSerializer,
    ExamSummarySerializer,
)

logger = logging.getLogger(__name__)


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
    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    pagination_class = DefaultPagination
    filter_backends = (DjangoFilterBackend,)
    filterset_class = ExamFilter

    def get_queryset(self) -> QuerySet[Exam]:
        queryset = _exam_queryset(self.request.user)
        return apply_ordering(queryset, self.request.query_params.get("ordering", ""))


class ExamDetailView(RetrieveAPIView):
    """GET /api/v1/exams/{id} -> ExamDetail (404 si no existe o no es visible)."""

    serializer_class = ExamDetailSerializer
    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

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
            description="409 ANALYSIS_IN_PROGRESS: ya existe un análisis en curso.",
        ),
    },
    parameters=[idempotency_header_parameter(required=False), replay_header_parameter()],
)
class StartAnalysisView(APIView):
    """POST /api/v1/exams/{id}/analysis -> {jobId} (job asíncrono del análisis)."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @idempotent(scope="analysis", required=False)
    def post(self, request: Request, exam_id: uuid.UUID) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        job_id = services.start_analysis(exam, request.user, request)
        return Response({"job_id": job_id}, status=status.HTTP_200_OK)


# --------------------------------------------------------------------------
# Documentos del expediente
# --------------------------------------------------------------------------

DOC_TYPE_ALIASES = {
    "power": ExamDocumentType.POWER,
    "poder": ExamDocumentType.POWER,
    "certificate": ExamDocumentType.CERTIFICATE,
    "certificado": ExamDocumentType.CERTIFICATE,
    "other": ExamDocumentType.OTHER,
    "otro": ExamDocumentType.OTHER,
}


@extend_schema(
    request=None,
    responses={
        200: ExamDocumentListResponseSerializer,
        201: ExamDocumentItemSerializer,
        400: OpenApiResponse(
            response=ApiErrorSerializer,
            description="400: archivo faltante, tipo inválido, magic bytes o tamaño.",
        ),
        404: OpenApiResponse(
            response=ApiErrorSerializer,
            description="404: examen no existe o no es visible.",
        ),
    },
)
class ExamDocumentListView(APIView):
    """GET /api/v1/exams/{id}/documents -> documentos del expediente.
    POST /api/v1/exams/{id}/documents -> sube un documento (multipart/form-data).

    POST acepta:
      - `file`      (requerido): PDF/PNG/JPG, validado por magic bytes + tamaño.
      - `doc_type`  (opcional, default POWER): POWER|CERTIFICATE|OTHER.
      - `note`      (opcional): nota libre del examinador (max 255).

    La subida NO dispara el análisis de IA. El examinador debe re-ejecutarlo
    para que el motor haga el OCR del nuevo PDF.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request: Request, exam_id: uuid.UUID) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        items: list[dict] = []
        for d in exam.documents.all():
            size = None
            if d.file:
                try:
                    size = d.file.size
                except (FileNotFoundError, ValueError):
                    size = None
            items.append(
                {
                    "id": str(d.id),
                    "doc_type": d.doc_type,
                    "filename": d.original_name,
                    "size": size,
                    "checksum_sha256": d.checksum_sha256,
                    "uploaded_at": d.created_at,
                    "url": request.build_absolute_uri(
                        reverse(
                            "exam-document-detail",
                            kwargs={
                                "exam_id": exam_id,
                                "doc_type": d.doc_type.lower(),
                            },
                        )
                    ),
                }
            )
        data = {"exam_id": str(exam_id), "count": len(items), "items": items}
        return Response(ExamDocumentListResponseSerializer(data).data)

    def post(self, request: Request, exam_id: uuid.UUID) -> Response:
        """Sube un ExamDocument (multipart). Devuelve el item creado (201)."""
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)

        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise ApiError(
                code="VALIDATION",
                message="Falta el archivo en el campo 'file'.",
                status_code=400,
            )

        raw_type = str(request.data.get("doc_type", ExamDocumentType.POWER)).upper()
        valid_types = {t.value for t in ExamDocumentType}
        if raw_type not in valid_types:
            raise ApiError(
                code="VALIDATION",
                message=f"Tipo de documento no válido: '{raw_type}'.",
                status_code=400,
                details={"validTypes": sorted(valid_types)},
            )

        # Magic bytes + tamaño (UPLOAD_MAX_MB). Lanza ApiError si falla.
        # Importante: validate_upload_file debe dejar el cursor al inicio
        # para que la lectura posterior del SHA-256 sea correcta. Si no lo
        # hace, el seek(0) de abajo lo normaliza.
        try:
            validate_upload_file(uploaded)
        finally:
            try:
                uploaded.seek(0)
            except Exception:  # noqa: BLE001
                pass

        sha = hashlib.sha256()
        for chunk in uploaded.chunks():
            sha.update(chunk)
        uploaded.seek(0)

        note = str(request.data.get("note", ""))[:255]

        doc = ExamDocument.objects.create(
            exam=exam,
            doc_type=raw_type,
            file=uploaded,
            original_name=uploaded.name or "documento",
            checksum_sha256=sha.hexdigest(),
            uploaded_by=request.user if request.user.is_authenticated else None,
            note=note,
        )

        record_audit_event(
            action=AuditAction.DOCUMENT_UPLOADED,
            resource_type="exam_document",
            resource_id=str(doc.id),
            actor=request.user,
            target=exam.file_number,
            payload={
                "docType": raw_type,
                "filename": doc.original_name,
                "size": uploaded.size,
                "sha256": doc.checksum_sha256,
            },
            request=request,
        )

        return Response(
            {
                "id": str(doc.id),
                "doc_type": doc.doc_type,
                "filename": doc.original_name,
                "size": uploaded.size,
                "checksum_sha256": doc.checksum_sha256,
                "uploaded_at": doc.created_at,
                "url": request.build_absolute_uri(
                    reverse(
                        "exam-document-detail",
                        kwargs={
                            "exam_id": exam_id,
                            "doc_type": doc.doc_type.lower(),
                        },
                    )
                ),
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="format",
            type=str,
            enum=["json"],
            required=False,
            description="json: envelope {exam_id, doc_type, source, metadata, file}.",
        ),
        OpenApiParameter(
            name="download",
            type=str,
            enum=["1"],
            required=False,
            description="'1' fuerza descarga (Content-Disposition: attachment).",
        ),
    ],
    responses={
        200: OpenApiResponse(description="Binario (FileResponse) o envelope JSON."),
        400: OpenApiResponse(response=ApiErrorSerializer, description="doc_type no reconocido."),
        404: OpenApiResponse(
            description='Binario: {"detail": str, "exists": false}. JSON: solo si no visible.',
        ),
    },
)
class ExamDocumentDetailView(APIView):
    """GET /api/v1/exams/{id}/documents/{doc_type} -> binario o envelope JSON."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    def get(self, request: Request, exam_id: uuid.UUID, doc_type: str) -> HttpResponseBase:
        canonical = DOC_TYPE_ALIASES.get(doc_type.lower())
        if canonical is None:
            return Response(
                {
                    "detail": f"Tipo de documento no válido: '{doc_type}'.",
                    "valid_types": ExamDocumentType.values,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        exam = get_object_or_404(
            visible_to(request.user).select_related("representative"),
            pk=exam_id,
        )

        doc = (
            ExamDocument.objects.filter(exam_id=exam.id, doc_type=canonical)
            .order_by("-created_at")
            .first()
        )

        if request.query_params.get("format", "").lower() == "json":
            payload = self._build_json_payload(request, exam, canonical, doc)
            return Response(ExamDocumentJsonResponseSerializer(payload).data)

        if doc is None or not doc.file:
            return Response(
                {
                    "detail": f"Sin documento de tipo '{canonical}' para este examen.",
                    "exists": False,
                    "hint": "Use ?format=json para obtener la metadata del poder.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            file_handle = doc.file.open("rb")
        except (FileNotFoundError, ValueError, OSError):
            return Response(
                {
                    "detail": f"El archivo de tipo '{canonical}' no está disponible en el storage.",
                    "exists": False,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return FileResponse(
            file_handle,
            filename=doc.original_name,
            as_attachment=request.query_params.get("download") == "1",
        )

    def _build_json_payload(
        self, request: Request, exam: Exam, canonical: str, doc: ExamDocument | None
    ) -> dict:
        metadata = self._extract_metadata(exam, canonical)
        file_info = self._extract_file_info(request, exam, canonical, doc)

        if file_info and metadata:
            source = "both"
        elif file_info:
            source = "file"
        elif metadata:
            source = "database"
        else:
            source = "none"

        return {
            "exam_id": str(exam.id),
            "doc_type": canonical,
            "source": source,
            "metadata": metadata,
            "file": file_info,
        }

    @staticmethod
    def _extract_metadata(exam: Exam, canonical: str) -> dict | None:
        if canonical != ExamDocumentType.POWER or not exam.representative_id:
            return None
        rep = exam.representative
        return {
            "name": rep.name,
            "firm": rep.firm,
            "power_number": rep.power_number,
            "power_date": rep.power_date.isoformat() if rep.power_date else None,
            "has_document_id": bool(rep.document_id),
        }

    @staticmethod
    def _extract_file_info(
        request: Request, exam: Exam, canonical: str, doc: ExamDocument | None
    ) -> dict | None:
        if doc is None or not doc.file:
            return None
        try:
            size = doc.file.size
        except (FileNotFoundError, ValueError):
            size = None
        base_url = reverse(
            "exam-document-detail",
            kwargs={"exam_id": exam.id, "doc_type": canonical.lower()},
        )
        return {
            "id": str(doc.id),
            "filename": doc.original_name,
            "size": size,
            "checksum_sha256": doc.checksum_sha256,
            "uploaded_at": doc.created_at.isoformat(),
            "inline_url": request.build_absolute_uri(base_url),
            "download_url": request.build_absolute_uri(f"{base_url}?download=1"),
        }


# --------------------------------------------------------------------------
# Dictamen PDF
# --------------------------------------------------------------------------


class ExamDraftPdfView(APIView):
    """GET /api/v1/exams/{exam_id}/draft/pdf -> application/pdf multi-página.

    Renderiza desde el borrador vivo (DraftDictamen, OneToOne `exam.draft`).
    Si existe `DraftDictamen.pdf` cacheado, lo sirve; si no, genera al vuelo
    con WeasyPrint (primario) o Playwright/Chromium (fallback).
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    def get(self, request: Request, exam_id: uuid.UUID) -> HttpResponse:
        exam = get_exam_or_404(exam_id)

        # `getattr` con default captura el RelatedObjectDoesNotExist del
        # reverse OneToOne: si el examen no tiene draft todavía, devuelve None.
        draft = getattr(exam, "draft", None)
        if draft is None:
            raise ApiError(
                "NOT_FOUND",
                "El examen no tiene dictamen generado todavía. Ejecute el análisis primero.",
                404,
            )

        # Camino rápido: PDF ya persistido (p. ej. al congelar por decisión
        # terminal en DraftDictamen.pdf). Se sirve sin re-renderizar.
        if draft.pdf and draft.pdf.name:
            try:
                with draft.pdf.open("rb") as fh:
                    return self._pdf_response(fh.read(), exam.file_number, draft)
            except (FileNotFoundError, ValueError, OSError):
                logger.warning(
                    "DraftDictamen.pdf (%s) no accesible; se regenera al vuelo.",
                    draft.pdf.name,
                )

        # `edited_by` es FK a User -> normalizar a string una sola vez.
        edited_by_name = ""
        if draft.edited_by_id:
            editor = draft.edited_by
            edited_by_name = editor.get_full_name() or editor.username

        html = render_to_string(
            "exams/dictamen_pdf.html",
            {
                "exam": exam,
                "draft": draft,
                # TextChoices -> "Aprobar" / "Denegar" / "Observar".
                # No usar diccionarios manuales: se desincronizan del enum.
                "recommendation_label": draft.get_recommendation_display(),
                "edited_by_name": edited_by_name,
                "products": exam.products.all(),
            },
            request=request,
        )

        try:
            pdf_bytes = render_html_to_pdf(html)
        except RuntimeError as exc:
            # Ambos motores fallaron -> 501. El frontend captura el no-ok y
            # cae al mock de 1 página con aviso honesto. Nunca devolvemos
            # HTML como si fuera PDF.
            logger.exception("Render PDF falló para exam %s", exam_id)
            raise ApiError("SERVER", str(exc), 501) from exc

        return self._pdf_response(pdf_bytes, exam.file_number, draft)

    @staticmethod
    def _pdf_response(pdf_bytes: bytes, file_number: str, draft) -> HttpResponse:
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        # Versión en el filename: dos versiones no se pisan en Descargas.
        response["Content-Disposition"] = (
            f'attachment; filename="dictamen-{file_number}-v{draft.version}.pdf"'
        )
        response["Cache-Control"] = "private, no-store"
        return response
