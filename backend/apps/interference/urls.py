"""Rutas de interferencias bajo /api/v1 (sin barra final)."""

from django.urls import path

from apps.interference import views

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/interferences",
        views.ExamInterferenceListView.as_view(),
        name="exam-interferences",
    ),
]
