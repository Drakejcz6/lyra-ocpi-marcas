"""Pruebas de los endpoints de auditoría: /exams/{id}/audit y /admin/audit-logs."""

import pytest
from rest_framework.test import APIClient

from apps.audit.services import record_audit_event
from apps.exams.models import Exam

pytestmark = pytest.mark.django_db

EXAM_AUDIT_URL = "/api/v1/exams/{exam_id}/audit"
ADMIN_LOGS_URL = "/api/v1/admin/audit-logs"

AUDIT_KEYS = {"id", "timestamp", "actor", "actorRole", "action", "target", "details"}


def _seed_events(exam: Exam) -> None:
    """Registra eventos de análisis y de login para los listados."""
    record_audit_event(
        action="ANALYSIS_STARTED",
        resource_type="exam",
        resource_id=str(exam.pk),
        target=exam.file_number,
        payload={"jobId": "abc"},
    )
    record_audit_event(
        action="ANALYSIS_COMPLETED",
        resource_type="exam",
        resource_id=str(exam.pk),
        target=exam.file_number,
        payload={"aiConfidence": 88.5},
    )
    record_audit_event(action="LOGIN", resource_type="user", resource_id="u1", target="login")


def test_exam_audit_contrato(examiner_client: APIClient, exam: Exam) -> None:
    """GET /exams/{id}/audit -> AuditEvent[] sin paginar, del más reciente al más antiguo."""
    _seed_events(exam)
    response = examiner_client.get(EXAM_AUDIT_URL.format(exam_id=exam.pk))
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert len(body) == 2
    assert all(set(item) == AUDIT_KEYS for item in body)
    first = body[0]
    assert first["action"] == "ANALYSIS_COMPLETED"  # orden -pk
    assert first["actor"] == "sistema"
    assert first["actorRole"] == "ADMIN"  # sistema se representa como ADMIN
    assert "aiConfidence" in first["details"]


def test_exam_audit_404_examen_inexistente(examiner_client: APIClient) -> None:
    import uuid

    response = examiner_client.get(EXAM_AUDIT_URL.format(exam_id=uuid.uuid4()))
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_admin_audit_logs_paginado(admin_client: APIClient, exam: Exam) -> None:
    """GET /admin/audit-logs (ADMIN) -> paginado {count, results}."""
    _seed_events(exam)
    response = admin_client.get(ADMIN_LOGS_URL)
    assert response.status_code == 200
    body = response.json()
    assert {"count", "next", "previous", "results"} <= set(body)
    assert body["count"] == 3


def test_admin_audit_logs_filtro_action(admin_client: APIClient, exam: Exam) -> None:
    """Filtro ?action= devuelta solo los eventos de esa acción."""
    _seed_events(exam)
    body = admin_client.get(ADMIN_LOGS_URL, {"action": "LOGIN"}).json()
    assert body["count"] == 1
    assert body["results"][0]["action"] == "LOGIN"

    body = admin_client.get(ADMIN_LOGS_URL, {"resourceType": "exam"}).json()
    assert body["count"] == 2


def test_admin_audit_logs_403_examiner(examiner_client: APIClient) -> None:
    response = examiner_client.get(ADMIN_LOGS_URL)
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"
