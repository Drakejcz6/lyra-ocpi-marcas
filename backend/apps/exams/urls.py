"""Rutas del app de exámenes.

Se montan bajo el prefijo global api/v1/ (ver config/urls.py), por lo que
aquí las rutas van SIN ese prefijo, igual que el resto de apps.
"""

from django.urls import path

from .views import (
    ExamDetailView,
    ExamDocumentDetailView,
    ExamDocumentListView,
    ExamListView,
    StartAnalysisView,
    ExamDraftPdfView,
)

urlpatterns = [
    # ---------------------------------------------------------------- exámenes
    path("exams", ExamListView.as_view(), name="exam-list"),
    path("exams/<uuid:exam_id>", ExamDetailView.as_view(), name="exam-detail"),
    path(
        "exams/<uuid:exam_id>/analysis",
        StartAnalysisView.as_view(),
        name="exam-start-analysis",
    ),
    # -------------------------------------------------------------- documentos
    path(
        "exams/<uuid:exam_id>/documents",
        ExamDocumentListView.as_view(),
        name="exam-documents",
    ),
    path(
        "exams/<uuid:exam_id>/draft/pdf",
        ExamDraftPdfView.as_view(),
        name="exam-draft-pdf",
    ),
    path(
        "exams/<uuid:exam_id>/documents/<slug:doc_type>",
        ExamDocumentDetailView.as_view(),
        name="exam-document-detail",
    ),
]
