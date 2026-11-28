"""Vistas de model_registry: listado de versiones y rollback (solo ADMIN, idempotente)."""

from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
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
from apps.model_registry.selectors import list_versions
from apps.model_registry.serializers import ModelVersionSerializer
from apps.model_registry.services import rollback_to_version


class ModelVersionsListView(generics.ListAPIView):
    """GET /admin/model-versions -> ModelVersion[] sin paginar.

    Orden del contrato (hallazgo P2.7): ACTIVE primero, luego SHADOW y al
    final ARCHIVED; dentro de cada grupo por fecha de entrenamiento desc.
    La lógica vive en el selector `list_versions` (apps/model_registry/
    selectors.py); la vista solo orquesta HTTP.
    """

    permission_classes = [IsAuthenticated, IsSupervisorOrAdmin]
    pagination_class = None
    serializer_class = ModelVersionSerializer

    def get_queryset(self) -> QuerySet[ModelVersion]:
        """Versiones ACTIVE -> SHADOW -> ARCHIVED por fecha desc (selector P2.7)."""
        return list_versions()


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
    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Ejecuta el rollback con las reglas de negocio y devuelve la versión."""
        version_id: str = str(kwargs["version_id"])
        version = rollback_to_version(version_id, request.user, request)
        return Response(ModelVersionSerializer(version).data)
