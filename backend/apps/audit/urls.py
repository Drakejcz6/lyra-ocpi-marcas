"""Rutas de auditoría bajo /api/v1."""

from django.urls import path

from apps.audit import views

urlpatterns = [
    path("exams/<uuid:exam_id>/audit", views.ExamAuditListView.as_view(), name="exam-audit"),
    path("admin/audit-logs", views.AdminAuditLogListView.as_view(), name="admin-audit-logs"),
]
