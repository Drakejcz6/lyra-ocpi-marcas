"""Pruebas de idempotencia de batch (hallazgo 2): el mismo lote no se duplica."""

import pytest
from rest_framework.test import APIClient

from apps.batch.models import BatchJob

pytestmark = pytest.mark.django_db

BATCH_URL = "/api/v1/batch"


def test_batch_duplicate_upload(examiner_client: APIClient, idempotency_key: str) -> None:
    """Mismo POST /batch con la misma clave -> un solo BatchJob y replay 201."""
    headers = {"Idempotency-Key": idempotency_key}
    payload = {"files": ["documento-a.pdf", "documento-b.png"]}

    first = examiner_client.post(BATCH_URL, payload, format="json", headers=headers)
    assert first.status_code == 201
    batch_id = first.json()["batchId"]

    second = examiner_client.post(BATCH_URL, payload, format="json", headers=headers)
    assert second.status_code == 201
    assert second.headers.get("X-Idempotent-Replay") == "true"
    assert second.json() == {"batchId": batch_id}

    assert BatchJob.objects.count() == 1
    job = BatchJob.objects.get(pk=batch_id)
    assert job.total_files == 2


def test_batch_missing_key_400(examiner_client: APIClient) -> None:
    """POST /batch sin Idempotency-Key -> 400 IDEMPOTENCY_KEY_REQUIRED."""
    response = examiner_client.post(BATCH_URL, {"files": ["documento-a.pdf"]}, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert BatchJob.objects.count() == 0


def test_batch_distinta_clave_crea_lotes_distintos(examiner_client: APIClient) -> None:
    """Claves distintas (lotes legítimos distintos) -> dos BatchJob."""
    first = examiner_client.post(
        BATCH_URL,
        {"files": ["uno.pdf"]},
        format="json",
        headers={"Idempotency-Key": "lote-1-uuid"},
    )
    second = examiner_client.post(
        BATCH_URL,
        {"files": ["dos.pdf"]},
        format="json",
        headers={"Idempotency-Key": "lote-2-uuid"},
    )
    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["batchId"] != second.json()["batchId"]
    assert BatchJob.objects.count() == 2
