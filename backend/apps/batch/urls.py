"""Rutas de batch bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.batch import views

urlpatterns = [
    # POST /batch (alta) y GET /batch (histórico) comparten ruta: despachador.
    path("batch", views.BatchCollectionView.as_view(), name="batch-collection"),
    path("batch/<uuid:batch_id>", views.BatchStatusView.as_view(), name="batch-status"),
]
