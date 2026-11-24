"""Rutas de exams bajo /api/v1 (sin barra final, contrato del frontend)."""

from django.urls import path

from apps.exams import views

urlpatterns = [
    path("exams", views.ExamListView.as_view(), name="exam-list"),
    path("exams/<uuid:exam_id>", views.ExamDetailView.as_view(), name="exam-detail"),
    path(
        "exams/<uuid:exam_id>/analysis",
        views.StartAnalysisView.as_view(),
        name="exam-start-analysis",
    ),
]
