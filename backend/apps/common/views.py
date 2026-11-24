"""Vistas transversales: healthcheck y estado de jobs asíncronos."""

import logging

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ApiError
from apps.common.jobs import get_job
from apps.common.serializers import HealthSerializer, JobStatusSerializer

logger = logging.getLogger("ocpi.jobs")


class HealthView(APIView):
    """GET /api/v1/health - healthcheck para Docker/monitorización."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(responses=HealthSerializer)
    def get(self, request):  # type: ignore[no-untyped-def]
        return Response(
            {
                "status": "ok",
                "app": "ocpi-backend",
                "version": settings.APP_VERSION,
                "time": timezone.now().isoformat(),
            }
        )


class JobStatusView(RetrieveAPIView):
    """GET /api/v1/jobs/{jobId} - estado del job (polling cada 2s del frontend)."""

    permission_classes = [AllowAny]
    serializer_class = JobStatusSerializer

    def get_object(self):  # type: ignore[no-untyped-def]
        job_id = str(self.kwargs["job_id"])
        job = get_job(job_id)
        if job is None:
            raise ApiError(
                code="NOT_FOUND",
                message="Trabajo no encontrado o expirado.",
                status_code=404,
            )
        if job.get("status") == "FAILED":
            logger.info("Job %s terminó con error: %s", job_id, job.get("error"))
        return job
