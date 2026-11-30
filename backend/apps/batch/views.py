"""Vistas de batch: alta (multipart o JSON, idempotente), estado y listado."""

import os

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, settings, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.batch import tasks
from apps.batch.models import ALLOWED_EXTENSIONS, BatchJob
from apps.batch.serializers import (
    BatchStatusSerializer,
    BatchUploadSerializer,
    BatchCreatedSerializer,
)
from apps.batch.services import assert_batch_limits, create_batch
from apps.common.exceptions import ApiError
from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.permissions import ROLE_SUPERVISOR, IsExaminerOrSupervisor
from apps.common.schema import ApiErrorSerializer
from apps.common.serializers import JobIdResponseSerializer
from apps.common.throttling import MethodScopedRateThrottle


def _visible_batches(user) -> QuerySet[BatchJob]:  # type: ignore[no-untyped-def]
    """Lotes visibles: SUPERVISOR ve todos, EXAMINER solo los suyos."""
    qs = BatchJob.objects.all()
    if getattr(user, "role", None) != ROLE_SUPERVISOR:
        qs = qs.filter(created_by=user)
    return qs


class BatchUploadView(APIView):
    """POST /batch -> {batchId} (201); acepta multipart o JSON {files: [...]}.

    Idempotente: exige Idempotency-Key; el mismo lote reenviado por reintento
    devuelve el mismo batchId (replay) sin duplicar archivos ni BatchJob.

    Throttling (hallazgo P2.1): scope `batch` (5/h) con
    MethodScopedRateThrottle porque BatchCollectionView comparte la ruta con
    GET (histórico) y ese GET de lectura no debe consumir la cuota de subida.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    throttle_classes = [MethodScopedRateThrottle]
    throttle_scope = "batch"

    @extend_schema(
        request=None,
        responses={
            201: JobIdResponseSerializer,
            400: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "400 INVALID_FILE_TYPE: el contenido del archivo no corresponde a "
                    "un formato permitido (PDF/PNG/JPG) o difiere del MIME/extensión "
                    "declarado (validación de magic bytes, hallazgo P2.3). "
                    "400 VALIDATION: tamaño sobre UPLOAD_MAX_MB/BATCH_MAX_FILE_MB, "
                    "lote fuera de rango (details.reason=BATCH_TOO_MANY_FILES) o "
                    "tamaño total sobre BATCH_MAX_TOTAL_MB "
                    "(details.reason=BATCH_TOTAL_TOO_LARGE, hallazgo P2.4)."
                ),
            ),
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "409 IDEMPOTENCY_CONFLICT: la misma Idempotency-Key fue usada "
                    "con un conjunto de archivos distinto (o por otro usuario)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
    )
    @idempotent(scope="batch", required=True)
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Valida formato/magic bytes y cantidad, crea el lote y lo encola."""
        uploaded = request.FILES.getlist("files")
        if uploaded:
            upload_serializer = BatchUploadSerializer(data={"files": uploaded})
            upload_serializer.is_valid(raise_exception=True)
            files: list = upload_serializer.validated_data["files"]
            names: list[str] = [uploaded_file.name or "" for uploaded_file in files]
        else:
            raw = request.data.get("files", [])
            names = list(raw) if isinstance(raw, (list, tuple)) else []
            names = [str(name) for name in names]

        for name in names:
            ext = os.path.splitext(name)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise ApiError(
                    code="VALIDATION",
                    message=f"Formato no permitido: {ext}. Use PDF, PNG o JPG.",
                    status_code=400,
                )

        assert_batch_limits(file_count=len(names))

        job = create_batch(file_names=names, created_by=request.user, request=request)
        tasks.process_batch.delay(str(job.pk))
        return Response(BatchCreatedSerializer({"batch_id": str(job.pk)}).data, status=201)


class BatchStatusView(APIView):
    """GET /batch/<id> -> BatchStatus (detalle con ítems).

    EXAMINER solo ve sus propios lotes; un id ajeno devuelve 404 (no 403),
    sin revelar la existencia del recurso.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]

    @extend_schema(responses=BatchStatusSerializer)
    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        job: BatchJob = get_object_or_404(_visible_batches(request.user), pk=kwargs["batch_id"])
        return Response(BatchStatusSerializer(job).data)


class BatchListView(generics.ListAPIView):
    """GET /batch -> BatchStatus[] sin paginar, ordenado por createdAt desc."""

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    pagination_class = None
    serializer_class = BatchStatusSerializer

    def get_queryset(self) -> QuerySet[BatchJob]:
        return _visible_batches(self.request.user).order_by("-created_at")


class BatchCollectionView(BatchUploadView):
    """Despachador de /batch: POST crea lote (heredado) y GET lista el histórico.

    El contrato usa la MISMA ruta para dos métodos distintos. POST se hereda de
    BatchUploadView para evitar re-dispatch (un DRF Request no puede re-envolverse
    en otra vista); GET delega en BatchListView inicializado con `setup()`.

    El throttle scoped es por método (MethodScopedRateThrottle): solo el POST
    consume el scope `batch`; el GET de lectura queda sin cuota de subida.
    """

    throttle_scope_map = {"POST": "batch", "GET": ""}

    @extend_schema(
        request=None,
        responses={
            201: JobIdResponseSerializer,
            400: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "400 INVALID_FILE_TYPE: magic bytes fuera de la lista blanca o "
                    "incoherentes con el MIME/extensión declarado; 400 VALIDATION: "
                    "tamaño sobre UPLOAD_MAX_MB/BATCH_MAX_FILE_MB, lote fuera de "
                    "rango (details.reason=BATCH_TOO_MANY_FILES) o tamaño total "
                    "sobre BATCH_MAX_TOTAL_MB (details.reason=BATCH_TOTAL_TOO_LARGE)."
                ),
            ),
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "409 IDEMPOTENCY_CONFLICT: la misma Idempotency-Key fue usada "
                    "con un conjunto de archivos distinto (o por otro usuario)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
        operation_id="batch_upload",
    )
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        if not getattr(settings, "BATCH_ENABLED", False):
            return Response(
                {
                    "detail": (
                        "El procesamiento por lotes no está habilitado: el pipeline "
                        "de importación real de archivos aún no está implementado. "
                        "Use el alta individual de expedientes."
                    ),
                    "code": "BATCH_DISABLED",
                },
                status=status.HTTP_501_NOT_IMPLEMENTED,
            )

    @extend_schema(
        request=None,
        responses=BatchStatusSerializer(many=True),
        operation_id="batch_list",
    )
    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Delega el listado de lotes."""
        view = BatchListView()
        view.setup(request, *args, **kwargs)
        view.format_kwarg = view.get_format_suffix(**kwargs)
        return view.get(request, *args, **kwargs)
