"""Rutas de la validación de Niza bajo /api/v1 (sin barra final)."""

from django.urls import path

from apps.niza import views

app_name = "niza"

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/niza-validation",
        views.ExamNizaValidationView.as_view(),
        name="exam-niza-validation",
    ),
]
