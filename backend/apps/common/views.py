"""Vistas transversales: healthchecks, estado de jobs y errores de framework.

Los handlers 404/500 devuelven el envelope {code, message} del contrato para
las rutas /api/*: los errores que produce el RESOLVER de URLs o el fallback
no-debug de Django salen por defecto como text/html, lo que viola el contrato
JSON del frontend (schemathesis los marca como "Undocumented Content-Type").
Fuera de /api/ (p. ej. el admin de Django) se conserva el comportamiento
nativo de Django.

Health checks (hallazgo P2.10): /health es el shallow para el healthcheck de
Docker/nginx (200 si el proceso vive); /health/db, /health/redis y
/health/celery son sondas individuales (200/503 con latencia y detalle);
/health/full agrega los tres (200 solo si todos ok) y queda restringido a
ADMIN o a la red interna (header X-Internal-Health-Token desde nginx).
La lógica de cada sonda vive en apps/common/services.py.
"""

import logging

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.defaults import page_not_found, server_error
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.exceptions import ApiError
from apps.common.jobs import get_job
from apps.common.permissions import IsAdminOrInternalHealthToken
from apps.common.serializers import (
    HealthComponentSerializer,
    HealthFullSerializer,
    HealthSerializer,
    JobStatusSerializer,
)
from apps.common.services import (
    STATUS_OK,
    ComponentHealth,
    check_celery,
    check_database,
    check_redis,
    full_health,
)

logger = logging.getLogger("ocpi.jobs")


def json_error_404(request: HttpRequest, exception: Exception | None = None) -> HttpResponse:
    """handler404 (config.urls): 404 con envelope del contrato en /api/*."""
    if request.path.startswith("/api/"):
        return JsonResponse({"code": "NOT_FOUND", "message": "Recurso no encontrado."}, status=404)
    return page_not_found(request, exception)


def json_error_500(request: HttpRequest) -> HttpResponse:
    """handler500 (config.urls): 500 con envelope uniforme, sin filtrar detalles."""
    if request.path.startswith("/api/"):
        return JsonResponse(
            {
                "code": "SERVER",
                "message": "Error interno del servidor. Contacte al administrador.",
            },
            status=500,
        )
    return server_error(request)


class HealthView(APIView):
    """GET /api/v1/health - healthcheck shallow para Docker/monitorización.

    Sin auth y SIEMPRE 200 si el proceso responde: es la sonda de liveness
    (no verifica dependencias; las profundas son /health/db, /health/redis,
    /health/celery y /health/full).
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(responses=HealthSerializer, auth=[])
    def get(self, request):  # type: ignore[no-untyped-def]
        return Response(
            {
                "status": "ok",
                "app": "ocpi-backend",
                "version": settings.APP_VERSION,
                "time": timezone.now().isoformat(),
            }
        )


class _ComponentHealthView(APIView):
    """Base de las sondas individuales: 200 ok / 503 down con el componente."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @staticmethod
    def _respond(component: ComponentHealth) -> Response:
        """200 si el componente está ok; 503 con el detalle si está caído."""
        return Response(
            component.to_payload(),
            status=200 if component.status == STATUS_OK else 503,
        )


class HealthDatabaseView(_ComponentHealthView):
    """GET /api/v1/health/db - `SELECT 1` contra PostgreSQL (200/503)."""

    @extend_schema(
        responses={
            200: HealthComponentSerializer,
            503: OpenApiResponse(HealthComponentSerializer, "Componente caído o inalcanzable."),
        },
        auth=[],
    )
    def get(self, request):  # type: ignore[no-untyped-def]
        return self._respond(check_database())


class HealthRedisView(_ComponentHealthView):
    """GET /api/v1/health/redis - `PING` contra Redis (200/503)."""

    @extend_schema(
        responses={
            200: HealthComponentSerializer,
            503: OpenApiResponse(HealthComponentSerializer, "Componente caído o inalcanzable."),
        },
        auth=[],
    )
    def get(self, request):  # type: ignore[no-untyped-def]
        return self._respond(check_redis())


class HealthCeleryView(_ComponentHealthView):
    """GET /api/v1/health/celery - `inspect().ping()` de workers (200/503)."""

    @extend_schema(
        responses={
            200: HealthComponentSerializer,
            503: OpenApiResponse(HealthComponentSerializer, "Componente caído o inalcanzable."),
        },
        auth=[],
    )
    def get(self, request):  # type: ignore[no-untyped-def]
        return self._respond(check_celery())


class HealthFullView(APIView):
    """GET /api/v1/health/full - agrega db + redis + celery (hallazgo P2.10).

    200 SOLO si los tres componentes responden; 503 con el detalle por
    componente para diagnóstico sin entrar al contenedor. Restringido a ADMIN
    autenticado o a la red interna de monitoreo (header
    `X-Internal-Health-Token`, inyectado por nginx): el detalle de
    infraestructura no se expone a la red de usuarios.
    """

    permission_classes = [IsAdminOrInternalHealthToken]

    @extend_schema(
        responses={
            200: HealthFullSerializer,
            503: OpenApiResponse(
                HealthFullSerializer,
                "Al menos un componente caído (ver campo `components`).",
            ),
        }
    )
    def get(self, request):  # type: ignore[no-untyped-def]
        status, components = full_health()
        payload = {
            "status": status,
            "app": "ocpi-backend",
            "version": settings.APP_VERSION,
            "time": timezone.now().isoformat(),
            "components": [component.to_payload() for component in components],
        }
        return Response(payload, status=200 if status == STATUS_OK else 503)


class JobStatusView(RetrieveAPIView):
    """GET /api/v1/jobs/{jobId} - estado del job (polling cada 2s del frontend).

    Público por diseño (healthcheck análogo): el jobId es un UUID v4 no
    adivinable que actúa como capability token; auth=[] lo plasma en el
    schema para que schemathesis no lo marque como "auth declarada no
    aplicada" (ignored_auth).

    Throttling con scope propio `jobs` (hallazgo P2.1): el polling del
    frontend es ~30 req/min por examen en curso; sin scope dedicado agotaría
    la cuota global `user` (200/h) y el frontend dejaría de ver el progreso.
    """

    permission_classes = [AllowAny]
    serializer_class = JobStatusSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "jobs"

    @extend_schema(responses=JobStatusSerializer, auth=[])
    def get(self, request, *args, **kwargs):  # type: ignore[no-untyped-def]
        return super().get(request, *args, **kwargs)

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
