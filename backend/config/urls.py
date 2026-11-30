"""Enrutado raíz del backend OCPI.

Todas las rutas de negocio viven bajo /api/v1 y cumplen el contrato del
frontend (src/shared/api/api-client.ts). Las URLs se declaran SIN barra
final para coincidir 1:1 con el cliente HTTP del frontend.

Orden de includes en `api_v1` (2026-11): los routers con rutas ESPECÍFICAS
bajo `/documents/*` (apps.documents: `documents/power`) van ANTES de
apps.exams, que declara el genérico `documents/<slug:doc_type>`. Sin este
orden, `GET /documents/power` matchea `<slug:doc_type>="power"` y cae en
`ExamDocumentDetailView` (404) en vez de `ExamPowerValidationView` (200).
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

api_v1 = [
    path("", include("apps.common.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.audit.urls")),
    # ---- Specific-first: documents antes que exams (ver docstring) --------
    path("", include("apps.documents.urls")),
    # ---- Exámenes y pestañas del panel de examen (contrato del frontend) ----
    path("", include("apps.exams.urls")),
    path("", include("apps.interference.urls")),
    path("", include("apps.niza.urls")),
    path("", include("apps.distinctiveness.urls")),
    path("", include("apps.dictamen.urls")),
    path("", include("apps.decisions.urls")),
    path("", include("apps.feedback.urls")),
    # ---------------------------------------------------------------- admin --
    path("", include("apps.admin_ops.urls")),
    path("", include("apps.model_registry.urls")),
    path("", include("apps.batch.urls")),
    path("", include("apps.glossary.urls")),
    # ------------------------------------------------------------ dashboard --
    path("", include("apps.dashboard.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    # OpenAPI 3.1 (fuente de verdad del contrato).
    path("api/schema.yaml", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Errores de framework (resolver de URLs / fallback no-debug) con el envelope
# JSON del contrato en /api/*: sin esto un 404/500 fuera de DRF devuelve
# text/html y schemathesis marca la divergencia (apps/common/views.py).
handler404 = "apps.common.views.json_error_404"
handler500 = "apps.common.views.json_error_500"
