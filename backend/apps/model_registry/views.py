"""Vistas de model_registry: listado de versiones y rollback (solo ADMIN)."""

from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdmin, IsSupervisorOrAdmin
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
    """POST /admin/model-versions/<id>/rollback -> ModelVersion activada."""

    permission_classes = [IsAuthenticated, IsAdmin]

    @extend_schema(request=None, responses=ModelVersionSerializer)
    def post(self, request, *args, **kwargs) -> Response:
        """Ejecuta el rollback con las reglas de negocio y devuelve la versión."""
        version_id: str = str(kwargs["version_id"])
        version = rollback_to_version(version_id, request.user, request)
        return Response(ModelVersionSerializer(version).data)
