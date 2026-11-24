"""Rutas de la distintividad bajo /api/v1 (sin barra final)."""

from django.urls import path

from apps.distinctiveness import views

urlpatterns = [
    path(
        "exams/<uuid:exam_id>/distinctiveness",
        views.ExamDistinctivenessView.as_view(),
        name="exam-distinctiveness",
    ),
]
