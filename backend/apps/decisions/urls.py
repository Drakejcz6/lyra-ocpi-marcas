"""Rutas de decisions bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.decisions import views

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/decision",
        views.DecisionView.as_view(),
        name="exam-decision",
    ),
]
