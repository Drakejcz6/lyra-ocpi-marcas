"""Vistas de batch: alta (multipart o JSON, idempotente), estado y listado."""

import os

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.batch import tasks
from apps.batch.models import ALLOWED_EXTENSIONS, MAX_FILES, BatchJob
from apps.batch.serializers import BatchStatusSerializer
from apps.batch.services import create_batch
from apps.common.exceptions import ApiError
from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.permissions import IsExaminerOrAbove
from apps.common.serializers import JobIdResponseSerializer


class BatchUploadView(APIView):
    """POST /batch -> {batchId} (201); acepta multipart o JSON {files: [...]}.

    Idempotente: exige Idempotency-Key; el mismo lote reenviado por reintento
    devuelve el mismo batchId (replay) sin duplicar archivos ni BatchJob.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrAbove]

    @extend_schema(
        request=None,
        responses={201: JobIdResponseSerializer},
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
    )
    @idempotent(scope="batch", required=True)
    def post(self, request, *args, **kwargs) -> Response:
        """Valida cantidad y formatos, crea el lote y encola su procesamiento."""
        uploaded = request.FILES.getlist("files")
        if uploaded:
            names: list[str] = [uploaded_file.name for uploaded_file in uploaded]
        else:
            raw = request.data.get("files", [])
            names = list(raw) if isinstance(raw, (list, tuple)) else []
            names = [str(name) for name in names]

        # El control de extensión aplica a ambas vías (JSON y multipart).
        for name in names:
            ext = os.path.splitext(name)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise ApiError(
                    code="VALIDATION",
                    message=f"Formato no permitido: {ext}. Use PDF, PNG o JPG.",
                    status_code=400,
                )

        if not 1 <= len(names) <= MAX_FILES:
            raise ApiError(
                code="VALIDATION",
                message=f"El lote admite un máximo de {MAX_FILES} archivos.",
                status_code=400,
            )

        job = create_batch(file_names=names, created_by=request.user, request=request)
        tasks.process_batch.delay(str(job.pk))
        return Response({"batch_id": str(job.pk)}, status=201)


class BatchStatusView(APIView):
    """GET /batch/<id> -> BatchStatus (detalle con ítems)."""

    permission_classes = [IsAuthenticated, IsExaminerOrAbove]

    @extend_schema(responses=BatchStatusSerializer)
    def get(self, request, *args, **kwargs) -> Response:
        """Devuelve el estado completo del lote solicitado."""
        job: BatchJob = get_object_or_404(BatchJob, pk=kwargs["batch_id"])
        return Response(BatchStatusSerializer(job).data)


class BatchListView(generics.ListAPIView):
    """GET /batch -> BatchStatus[] sin paginar, ordenado por createdAt desc."""

    permission_classes = [IsAuthenticated, IsExaminerOrAbove]
    pagination_class = None
    serializer_class = BatchStatusSerializer

    def get_queryset(self):
        """Todos los lotes, del más reciente al más antiguo."""
        return BatchJob.objects.all().order_by("-created_at")


class BatchCollectionView(BatchUploadView):
    """Despachador de /batch: POST crea lote (heredado) y GET lista el histórico.

    El contrato usa la MISMA ruta para dos métodos distintos. POST se hereda de
    BatchUploadView para evitar re-dispatch (un DRF Request no puede re-envolverse
    en otra vista); GET delega en BatchListView inicializado con `setup()`.
    """

    @extend_schema(
        request=None,
        responses={201: JobIdResponseSerializer},
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
        operation_id="batch_upload",
    )
    def post(self, request, *args, **kwargs) -> Response:
        """Delega en BatchUploadView (POST crea el lote)."""
        return BatchUploadView.post(self, request, *args, **kwargs)

    @extend_schema(
        request=None,
        responses=BatchStatusSerializer(many=True),
        operation_id="batch_list",
    )
    def get(self, request, *args, **kwargs) -> Response:
        """Delega el listado de lotes."""
        view = BatchListView()
        view.setup(request, *args, **kwargs)
        # `dispatch()` es quien inicializa format_kwarg; al delegar sin dispatch
        # hay que reproducir esa inicialización (APIView.get_format_suffix).
        view.format_kwarg = view.get_format_suffix(**kwargs)
        return view.get(request, *args, **kwargs)
