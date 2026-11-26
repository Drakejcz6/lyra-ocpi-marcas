"""Pruebas transversales: health público, jobs inexistentes y formato de error."""

import uuid

import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

HEALTH_URL = "/api/v1/health"


def test_health_publico_sin_autenticacion(api_client: APIClient) -> None:
    """GET /health no exige token (para healthcheck de Docker/nginx)."""
    response = api_client.get(HEALTH_URL)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "ocpi-backend"
    assert body["version"]


def test_job_inexistente_404(api_client: APIClient) -> None:
    """GET /jobs/{id} desconocido -> 404 {code, message}."""
    response = api_client.get(f"/api/v1/jobs/{uuid.uuid4().hex}")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"code", "message"}
    assert body["code"] == "NOT_FOUND"


def test_job_estado_tras_creacion(api_client: APIClient) -> None:
    """GET /jobs/{id} devuelve el JobStatus creado en cache (claves camelCase)."""
    from apps.common.jobs import create_job, update_job

    job_id = create_job("Prueba")
    update_job(job_id, status="RUNNING", progress=40, stage="Trabajando")
    response = api_client.get(f"/api/v1/jobs/{job_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["jobId"] == job_id
    assert body["status"] == "RUNNING"
    assert body["progress"] == 40
    assert body["stage"] == "Trabajando"
    assert body["result"] is None


def test_error_401_formato_contrato(api_client: APIClient) -> None:
    """Cualquier endpoint protegido sin token -> {code, message} uniformes."""
    response = api_client.get("/api/v1/exams")
    assert response.status_code == 401
    body = response.json()
    assert set(body) >= {"code", "message"}
    assert body["code"] == "UNAUTHORIZED"


def test_error_404_formato_contrato(api_client: APIClient, examiner_client: APIClient) -> None:
    """Ruta de examen inexistente -> NOT_FOUND con message."""
    response = examiner_client.get(f"/api/v1/exams/{uuid.uuid4()}")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert body["message"]


def test_error_403_formato_contrato(examiner_client: APIClient) -> None:
    """403 uniforme con code=FORBIDDEN."""
    response = examiner_client.get("/api/v1/admin/monitoring")
    assert response.status_code == 403
    body = response.json()
    assert body["code"] == "FORBIDDEN"
