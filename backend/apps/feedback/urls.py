"""Rutas de feedback bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.feedback import views

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/feedback",
        views.FeedbackView.as_view(),
        name="exam-feedback",
    ),
    path(
        "exams/<uuid:exam_id>/feedback/count",
        views.FeedbackPendingCountView.as_view(),
        name="exam-feedback-count",
    ),
]
