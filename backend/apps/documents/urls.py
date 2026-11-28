"""Rutas de documentos bajo /api/v1 (sin barra final)."""

from django.urls import path

from apps.documents import views

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/documents/power",
        views.ExamPowerValidationView.as_view(),
        name="exam-power-validation",
    ),
]
