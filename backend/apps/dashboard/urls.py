"""Rutas de dashboard bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.dashboard import views

urlpatterns = [
    path("dashboard/summary", views.DashboardSummaryView.as_view(), name="dashboard-summary"),
]
