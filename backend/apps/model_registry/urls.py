"""Rutas de model_registry bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.model_registry import views

urlpatterns = [
    path("admin/model-versions", views.ModelVersionsListView.as_view(), name="model-versions"),
    path(
        "admin/model-versions/<uuid:version_id>/rollback",
        views.RollbackView.as_view(),
        name="model-version-rollback",
    ),
]
