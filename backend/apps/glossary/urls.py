"""Rutas de glossary bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.glossary import views

urlpatterns = [
    path("glossary/niza", views.GlossarySearchView.as_view(), name="glossary-niza"),
]
