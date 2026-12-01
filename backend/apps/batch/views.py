"""Vistas de batch: alta (JSON con exam_ids), estado y listado."""

import uuid

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.batch import tasks
from apps.batch.models import BatchJob
from apps.batch.serializers import (
    BatchCreatedSerializer,
    BatchCreateSerializer,
    BatchStatusSerializer,
)
from apps.batch.services import create_batch
from apps.common.exceptions import ApiError
from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.permissions import ROLE_SUPERVISOR, IsExaminerOrSupervisor
from apps.common.schema import ApiErrorSerializer
from apps.common.throttling import MethodScopedRateThrottle


def _visible_batches(user) -> QuerySet[BatchJob]:  # type: ignore[no-untyped-def]
    """Lotes visibles: SUPERVISOR ve todos, EXAMINER solo los suyos."""
    qs = BatchJob.objects.all()
    if getattr(user, "role", None) != ROLE_SUPERVISOR:
        qs = qs.filter(created_by=user)
    return qs


def _resolve_exams_for_batch(exam_ids: list, user) -> list:
    """Resuelve y valida los exams del lote.

    - Filtra por `visible_to(user)` (mismo criterio de tenancy que /exams).
    - 404 agregado si falta algún exam_id (no revela cuáles existen).
    - 400 si algún exam está en estado no elegible (APPROVED/REJECTED).
    """
    from apps.exams.models import ExamStatus  # import diferido
    from apps.exams.selectors import visible_to

    ids_str = [str(eid) for eid in exam_ids]
    qs = visible_to(user).filter(pk__in=ids_str).select_related("applicant")
    by_id = {str(exam.pk): exam for exam in qs}

    missing = [eid for eid in ids_str if eid not in by_id]
    if missing:
        raise ApiError(
            code="NOT_FOUND",
            message=f"{len(missing)} expediente(s) no encontrado(s) o no visibles.",
            status_code=404,
            details={"missingExamIds": missing},
        )

    exams = [by_id[eid] for eid in ids_str]
    ineligible = [e for e in exams if e.status in (ExamStatus.APPROVED, ExamStatus.REJECTED)]
    if ineligible:
        raise ApiError(
            code="VALIDATION",
            message=(
                "Algunos expedientes no son elegibles para un lote "
                "(ya aprobados o rechazados)."
            ),
            status_code=400,
            details={
                "reason": "BATCH_INELIGIBLE_EXAMS",
                "examIds": [str(e.pk) for e in ineligible],
            },
        )
    return exams


class BatchCreateView(APIView):
    """POST /batch -> {batchId} (201); payload JSON {exam_ids: [UUID, ...]}.

    Idempotente: exige Idempotency-Key; el mismo lote reenviado por reintento
    devuelve el mismo batchId (replay) sin duplicar BatchJob.

    Throttling (scope `batch`): solo el POST consume la cuota; el GET de
    lectura de BatchCollectionView queda libre.
    """

    permission_classes = [IsAuthenticated, IsExaminerOrSupervisor]
    throttle_classes = [MethodScopedRateThrottle]
    throttle_scope = "batch"

    @extend_schema(
        request=BatchCreateSerializer,
        # Schema alineado con la respuesta REAL: el método devuelve
        # BatchCreatedSerializer({"batch_id": ...}).data, que tras el renderer
        # camelCase llega al cliente como {batchId}.
        responses={
            201: BatchCreatedSerializer,
            400: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "400 VALIDATION: lote vacío (BATCH_EMPTY), excede el máximo "
                    "(BATCH_TOO_MANY_ITEMS) o expedientes no elegibles "
                    "(BATCH_INELIGIBLE_EXAMS)."
                ),
            ),
            404: OpenApiResponse(
                response=ApiErrorSerializer,
                description="404 NOT_FOUND: algún exam_id no existe o no es visible.",
            ),
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "409 IDEMPOTENCY_CONFLICT: la misma Idempotency-Key fue usada "
                    "con un conjunto de exam_ids distinto (o por otro usuario)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
    )
    @idempotent(scope="batch", required=True)
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Valida exam_ids, resuelve elegibilidad y crea el lote."""
        serializer = BatchCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exam_ids: list = serializer.validated_data["exam_ids"]

        exams = _resolve_exams_for_batch(exam_ids, request.user)
        job = create_batch(exams=exams, created_by=request.user, request=request)
        tasks.process_batch.delay(str(job.pk))
        return Response(BatchCreatedSerializer({"batch_id": str(job.pk)}).data, status=201)


class BatchStatusView(APIView):
    """GET /batch/<id> -> BatchStatus (detalle con ítems).

    EXAMINER solo ve sus propios lotes; un id ajeno devuelve 404 (no 403).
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


class BatchCollectionView(BatchCreateView):
    """Despachador de /batch: POST crea lote (heredado) y GET lista el histórico.

    El contrato usa la MISMA ruta para dos métodos distintos. POST se hereda
    de BatchCreateView; GET delega en BatchListView inicializado con `setup()`.
    """

    throttle_scope_map = {"POST": "batch", "GET": ""}

    @extend_schema(
        request=BatchCreateSerializer,
        responses={
            201: BatchCreatedSerializer,
            400: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "400 VALIDATION: lote vacío (BATCH_EMPTY), excede el máximo "
                    "(BATCH_TOO_MANY_ITEMS) o expedientes no elegibles "
                    "(BATCH_INELIGIBLE_EXAMS)."
                ),
            ),
            404: OpenApiResponse(
                response=ApiErrorSerializer,
                description="404 NOT_FOUND: algún exam_id no existe o no es visible.",
            ),
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "409 IDEMPOTENCY_CONFLICT: la misma Idempotency-Key fue usada "
                    "con un conjunto de exam_ids distinto (o por otro usuario)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=True), replay_header_parameter()],
        operation_id="batch_create",
    )
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        return super().post(request, *args, **kwargs)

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