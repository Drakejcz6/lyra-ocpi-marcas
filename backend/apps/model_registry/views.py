"""Vistas de model_registry: listado de versiones y rollback (solo ADMIN, idempotente)."""

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.idempotency import (
    idempotency_header_parameter,
    idempotent,
    replay_header_parameter,
)
from apps.common.permissions import IsAdmin, IsSupervisorOrAdmin
from apps.common.schema import ApiErrorSerializer
from apps.model_registry.models import ModelVersion
from apps.model_registry.serializers import ModelVersionSerializer
from apps.model_registry.services import rollback_to_version


class ModelVersionsListView(generics.ListAPIView):
    """GET /admin/model-versions -> ModelVersion[] sin paginar (-trainedAt)."""

    permission_classes = [IsAuthenticated, IsSupervisorOrAdmin]
    pagination_class = None
    serializer_class = ModelVersionSerializer

    def get_queryset(self):
        """Versiones ordenadas de más nueva a más antigua."""
        return ModelVersion.objects.all().order_by("-trained_at")


class RollbackView(APIView):
    """POST /admin/model-versions/<id>/rollback -> ModelVersion activada.

    Idempotente con header opcional: dos admins simultáneos se serializan con
    `select_for_update` (el segundo recibe 409 ALREADY_ACTIVE si apunta a la
    misma versión ya activada por el primero).

    Throttling (hallazgo P2.1): scope `rollback` (5/h) — activar una versión
    cambia el modelo de inferencia en caliente; el throttle acota palancas
    erráticas o abusivas (el candado de fila ya serializa la concurrencia).
    """

    permission_classes = [IsAuthenticated, IsAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "rollback"

    @extend_schema(
        request=None,
        responses={
            200: ModelVersionSerializer,
            409: OpenApiResponse(
                response=ApiErrorSerializer,
                description=(
                    "Conflictos de negocio: ALREADY_ACTIVE (la versión ya está "
                    "activa), F1_DEGRADATION (la guardia de F1 aborta el "
                    "despliegue) o ROLLBACK_IN_PROGRESS (otro rollback en curso)."
                ),
            ),
        },
        parameters=[idempotency_header_parameter(required=False), replay_header_parameter()],
    )
    @idempotent(scope="rollback", required=False)
    def post(self, request, *args, **kwargs) -> Response:
        """Ejecuta el rollback con las reglas de negocio y devuelve la versión."""
        version_id: str = str(kwargs["version_id"])
        version = rollback_to_version(version_id, request.user, request)
        return Response(ModelVersionSerializer(version).data)
