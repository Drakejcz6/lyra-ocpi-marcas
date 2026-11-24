"""Rutas del dictamen bajo /api/v1 (sin barra final)."""

from django.urls import path

from apps.dictamen import views

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/draft/pdf",
        views.DraftPdfView.as_view(),
        name="exam-draft-pdf",
    ),
    path(
        "exams/<uuid:exam_id>/draft",
        views.ExamDraftView.as_view(),
        name="exam-draft",
    ),
]
