"""Rutas transversales bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.common import views

urlpatterns = [
    path("health", views.HealthView.as_view(), name="health"),
    # Health checks profundos (hallazgo P2.10): sondas individuales 200/503
    # para liveness/readiness por componente y agregado para monitoreo.
    path("health/db", views.HealthDatabaseView.as_view(), name="health-db"),
    path("health/redis", views.HealthRedisView.as_view(), name="health-redis"),
    path("health/celery", views.HealthCeleryView.as_view(), name="health-celery"),
    path("health/full", views.HealthFullView.as_view(), name="health-full"),
    path("jobs/<str:job_id>", views.JobStatusView.as_view(), name="job-status"),
]
