"""Rutas transversales bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.common import views

urlpatterns = [
    path("health", views.HealthView.as_view(), name="health"),
    path("jobs/<str:job_id>", views.JobStatusView.as_view(), name="job-status"),
]
