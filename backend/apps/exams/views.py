"""Vistas de exámenes: lista, detalle, análisis de IA y documentos del expediente."""

import uuid

from django.db.models import QuerySet
from django.http import FileResponse, HttpResponseBase
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import serializers, status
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
from apps.common.permissions import IsExaminerOrSupervisor
from apps.common.schema import ApiErrorSerializer
from apps.common.serializers import JobIdResponseSerializer
from apps.exams import services
from apps.exams.models import Exam, ExamDocument, ExamDocumentType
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
    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    pagination_class = DefaultPagination
    filter_backends = (DjangoFilterBackend,)
    filterset_class = ExamFilter

    def get_queryset(self) -> QuerySet[Exam]:
        queryset = _exam_queryset(self.request.user)
        return apply_ordering(queryset, self.request.query_params.get("ordering", ""))


class ExamDetailView(RetrieveAPIView):
    """GET /api/v1/exams/{id} -> ExamDetail (404 si no existe o no es visible).

    Incluye `representative` (metadata del poder: nombre, bufete, número,
    fecha) porque `_exam_queryset` hace select_related("representative").
    El binario escaneado del poder NO viaja aquí: ver .../documents/power.
    """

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

    Solo EXAMINER (dueño o bandeja compartida) y SUPERVISOR.
    ADMIN no dispara análisis: es un acto sustantivo de negocio.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @idempotent(scope="analysis", required=False)
    def post(self, request: Request, exam_id: uuid.UUID) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        job_id = services.start_analysis(exam, request.user, request)
        return Response({"job_id": job_id}, status=status.HTTP_200_OK)


# --------------------------------------------------------------------------
# Documentos del expediente (implementación real sobre ExamDocument)
#
# Reglas de contrato:
# - RBAC y visibilidad idénticos al resto del app (IsExaminerOrSupervisor
#   + visible_to); NUNCA se consulta Exam sin las reglas de visibilidad.
# - doc_type desconocido -> 400 (error del cliente).
# - doc_type válido sin documento -> 404 estructurado (recurso opcional
#   ausente: el frontend muestra "sin documento", no un error de sistema).
# - El frontend pinta los tabs a partir de GET .../documents, no a ciegas.
#
# Fuentes de verdad:
# - Metadata del poder (número, fecha, apoderado, bufete): Postgres
#   (Representative). Viaja en GET /exams/{id}.representative.
# - PDF/imagen escaneado del poder: ExamDocument(doc_type=POWER) + storage.
#   Viaja en GET .../documents/power (binario).
# - ?format=json unifica ambas fuentes en un envelope {source, metadata, file}.
# --------------------------------------------------------------------------

# Alias que usa el frontend (inglés/minúscula) -> valores canónicos del modelo.
DOC_TYPE_ALIASES = {
    "power": ExamDocumentType.POWER,
    "poder": ExamDocumentType.POWER,
    "certificate": ExamDocumentType.CERTIFICATE,
    "certificado": ExamDocumentType.CERTIFICATE,
    "other": ExamDocumentType.OTHER,
    "otro": ExamDocumentType.OTHER,
}


class ExamDocumentItemSerializer(serializers.Serializer):
    """Ítem del listado de documentos. TODO(migrar): mover a serializers.py."""

    id = serializers.UUIDField()
    doc_type = serializers.ChoiceField(choices=ExamDocumentType.choices)
    filename = serializers.CharField()
    size = serializers.IntegerField(allow_null=True)
    checksum_sha256 = serializers.CharField()
    uploaded_at = serializers.DateTimeField()
    url = serializers.URLField()


class ExamDocumentListResponseSerializer(serializers.Serializer):
    """Contrato de respuesta del listado. TODO(migrar): mover a serializers.py."""

    exam_id = serializers.UUIDField()
    count = serializers.IntegerField()
    items = ExamDocumentItemSerializer(many=True)


class ExamDocumentPowerMetadataSerializer(serializers.Serializer):
    """Metadata del poder que vive en Postgres (Representative).

    document_id NO se expone: es PII cifrada con AES-GCM. Solo se indica si
    está presente, para que el frontend muestre "registrado" / "no registrado".
    """

    name = serializers.CharField()
    firm = serializers.CharField()
    power_number = serializers.CharField()
    power_date = serializers.DateField(allow_null=True)
    has_document_id = serializers.BooleanField()


class ExamDocumentFileInfoSerializer(serializers.Serializer):
    """Metadatos del archivo escaneado (ExamDocument + storage)."""

    id = serializers.UUIDField()
    filename = serializers.CharField()
    size = serializers.IntegerField(allow_null=True)
    checksum_sha256 = serializers.CharField()
    uploaded_at = serializers.DateTimeField()
    inline_url = serializers.URLField()
    download_url = serializers.URLField()


class ExamDocumentJsonResponseSerializer(serializers.Serializer):
    """Envelope unificado del modo ?format=json.

    - source = "both"     -> metadata (Postgres) + file (storage).
    - source = "file"     -> solo archivo (p. ej. CERTIFICATE sin metadata).
    - source = "database" -> solo metadata (POWER sin PDF adjunto).
    - source = "none"     -> ni archivo ni metadata (subrecurso opcional ausente).
    """

    exam_id = serializers.UUIDField()
    doc_type = serializers.ChoiceField(choices=ExamDocumentType.choices)
    source = serializers.ChoiceField(choices=["both", "file", "database", "none"])
    metadata = ExamDocumentPowerMetadataSerializer(allow_null=True)
    file = ExamDocumentFileInfoSerializer(allow_null=True)


@extend_schema(
    request=None,
    responses={
        200: ExamDocumentListResponseSerializer,
        404: OpenApiResponse(
            response=ApiErrorSerializer,
            description=(
                "404: el examen no existe o no es visible para el usuario "
                "(mismas reglas de visibilidad que GET /exams/{id})."
            ),
        ),
    },
)
class ExamDocumentListView(APIView):
    """GET /api/v1/exams/{id}/documents -> documentos procesales del expediente.

    No incluye la reproducción de la marca: esa es Exam.sign_image y viaja en
    ExamDetail. Aquí solo ExamDocument (PODER, CERTIFICADO, OTRO).
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    def get(self, request: Request, exam_id: uuid.UUID) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        items: list[dict] = []
        for d in exam.documents.all():
            # El archivo puede no existir en el storage (p. ej. importado sin
            # binario): mejor null que un 500 por .size().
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
                    # reverse(): no hardcodear el prefijo de la API (si algún
                    # día se monta bajo otro SCRIPT_NAME/proxy, sigue bien).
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


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="format",
            type=str,
            enum=["json"],
            required=False,
            description=(
                "json: devuelve el envelope {exam_id, doc_type, source, metadata, file} "
                "con metadata de Postgres y disponibilidad del archivo. "
                "Sin este parámetro: devuelve el archivo binario (404 si no existe)."
            ),
        ),
        OpenApiParameter(
            name="download",
            type=str,
            enum=["1"],
            required=False,
            description=(
                "Solo en modo binario: '1' fuerza descarga (Content-Disposition: attachment)."
            ),
        ),
    ],
    responses={
        200: OpenApiResponse(
            description=(
                "Modo binario: FileResponse con el archivo "
                "(Content-Disposition inline salvo ?download=1). "
                "Modo json: envelope ExamDocumentJsonResponseSerializer."
            ),
        ),
        400: OpenApiResponse(
            response=ApiErrorSerializer,
            description="400: doc_type no reconocido (no pertenece a ExamDocumentType).",
        ),
        404: OpenApiResponse(
            description=(
                'Modo binario: 404 JSON {"detail": str, "exists": false} si el '
                "examen no existe/no es visible, o si no hay archivo de ese tipo "
                "(recurso opcional ausente, caso normal). "
                "Modo json: solo 404 si el examen no es visible; ausencia de "
                "archivo/metadata se reporta con source='none' (200)."
            ),
        ),
    },
)
class ExamDocumentDetailView(APIView):
    """GET /api/v1/exams/{id}/documents/{doc_type} -> archivo (binario) o envelope JSON.

    Fuentes de verdad:
    - PDF escaneado: ExamDocument(doc_type=POWER/CERTIFICATE/OTHER) + storage.
    - Metadata del poder: Representative en Postgres (power_number, power_date,
      name, firm).

    Comportamiento:
    - Sin ?format=json: devuelve el binario (backward compatible). 404 si no
      hay archivo o si el examen no es visible.
    - ?format=json: devuelve siempre 200 si el examen es visible, con
      source in {"both","file","database","none"}. El frontend puede así
      decidir si pintar el PDF, la metadata, ambas o "sin documento".
    """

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

        # Visibilidad ANTES de tocar datos: no se revela nada de exámenes
        # que el usuario no puede ver. Mismas reglas que GET /exams/{id}.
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

        # -------- Modo binario (contrato actual) --------
        if doc is None or not doc.file:
            return Response(
                {
                    "detail": f"Sin documento de tipo '{canonical}' para este examen.",
                    "exists": False,
                    "hint": (
                        "Use ?format=json para obtener la metadata del poder "
                        "desde Postgres aunque no haya PDF adjunto."
                    ),
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            file_handle = doc.file.open("rb")
        except (FileNotFoundError, ValueError, OSError):
            # El FileField tiene nombre pero el binario no está en storage
            # (p. ej. importado sin archivo): 404 estructurado, no 500.
            return Response(
                {
                    "detail": (
                        f"El archivo de tipo '{canonical}' no está disponible en el storage."
                    ),
                    "exists": False,
                    "hint": (
                        "Use ?format=json para obtener la metadata del poder "
                        "desde Postgres aunque el binario falte."
                    ),
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return FileResponse(
            file_handle,
            filename=doc.original_name,
            as_attachment=request.query_params.get("download") == "1",
        )

    # ------------------------------------------------------------------ helpers

    def _build_json_payload(
        self,
        request: Request,
        exam: Exam,
        canonical: str,
        doc: ExamDocument | None,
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
        """Metadata del expediente en Postgres.

        Hoy solo POWER tiene metadata propia (en Representative). CERTIFICATE
        y OTHER no tienen contraparte estructurada todavía.
        """
        if canonical != ExamDocumentType.POWER or not exam.representative_id:
            return None
        rep = exam.representative
        return {
            "name": rep.name,
            "firm": rep.firm,
            "power_number": rep.power_number,
            "power_date": rep.power_date.isoformat() if rep.power_date else None,
            # document_id es PII cifrada con AES-GCM: NUNCA se envía en claro.
            "has_document_id": bool(rep.document_id),
        }

    @staticmethod
    def _extract_file_info(
        request: Request,
        exam: Exam,
        canonical: str,
        doc: ExamDocument | None,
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
