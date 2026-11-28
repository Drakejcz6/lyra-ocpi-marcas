"""Rutas de admin_ops bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.admin_ops import views

urlpatterns = [
    path("admin/retrain", views.RetrainView.as_view(), name="admin-retrain"),
    path("admin/monitoring", views.MonitoringView.as_view(), name="admin-monitoring"),
]
