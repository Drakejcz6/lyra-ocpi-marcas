"""Pruebas del procesamiento por lotes: JSON, multipart, límite, estado e idempotencia.

POST /batch exige el header Idempotency-Key desde el hallazgo de idempotencia;
cada POST de estos tests usa una clave nueva (uuid v4).
"""

import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

BATCH_URL = "/api/v1/batch"


def _idem_key() -> str:
    """Clave Idempotency-Key nueva por llamada."""
    return str(uuid.uuid4())


def test_post_json_tres_archivos_completa(examiner_client: APIClient, examiner_user: User) -> None:
    """POST /batch JSON {files:[3]} -> 201 {batchId}; EAGER deja el lote COMPLETED."""
    files = ["solicitud-cafe.pdf", "solicitud-agua.png", "solicitud-ron.jpg"]
    response = examiner_client.post(
        BATCH_URL,
        {"files": files},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"batchId"}
    batch_id = body["batchId"]

    status = examiner_client.get(f"{BATCH_URL}/{batch_id}")
    assert status.status_code == 200
    batch = status.json()
    assert batch["total"] == 3
    assert batch["processed"] == 3
    assert batch["failed"] == 0
    assert batch["status"] == "COMPLETED"
    assert len(batch["items"]) == 3
    for item in batch["items"]:
        assert item["status"] == "DONE"
        assert item["examId"] is not None
        assert item["confidence"] is not None
        assert item["error"] is None

    from apps.exams.models import Exam

    examenes = Exam.objects.filter(pk__in=[item["examId"] for item in batch["items"]])
    assert examenes.count() == 3
    assert all(exam.status == "AI_COMPLETED" for exam in examenes)


def test_post_once_filas_400(examiner_client: APIClient) -> None:
    """11 archivos superan el máximo de 10 -> 400 VALIDATION."""
    files = [f"doc{i}.pdf" for i in range(11)]
    response = examiner_client.post(
        BATCH_URL,
        {"files": files},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION"


def test_post_vacio_400(examiner_client: APIClient) -> None:
    """0 archivos -> 400 VALIDATION."""
    response = examiner_client.post(
        BATCH_URL,
        {"files": []},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 400


def test_post_formato_no_permitido_400(examiner_client: APIClient) -> None:
    """Extensión fuera de PDF/PNG/JPG -> 400 VALIDATION con mensaje."""
    response = examiner_client.post(
        BATCH_URL,
        {"files": ["documento.docx"]},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION"
    assert "docx" in response.json()["message"]


def test_post_multipart(examiner_client: APIClient) -> None:
    """POST /batch multipart con 2 archivos -> 201 y lote COMPLETED.

    Los fixtures llevan las firmas reales (hallazgo P2.3): desde la
    validación de magic bytes, un PNG sin la firma \\x89PNG\\r\\n\\x1a\\n
    (o un PDF sin %PDF-) se rechaza con 400 INVALID_FILE_TYPE.
    """
    uploads = [
        SimpleUploadedFile(
            "marca-a.pdf",
            b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF",
            content_type="application/pdf",
        ),
        SimpleUploadedFile(
            "marca-b.png",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02",
            content_type="image/png",
        ),
    ]
    response = examiner_client.post(
        BATCH_URL,
        {"files": uploads},
        format="multipart",
        headers={"Idempotency-Key": _idem_key()},
    )
    assert response.status_code == 201
    batch_id = response.json()["batchId"]
    batch = examiner_client.get(f"{BATCH_URL}/{batch_id}").json()
    assert batch["status"] == "COMPLETED"
    assert batch["total"] == 2
    assert all(item["status"] == "DONE" for item in batch["items"])


def test_lista_lotes(examiner_client: APIClient) -> None:
    """GET /batch -> BatchStatus[] ordenado por createdAt desc."""
    examiner_client.post(
        BATCH_URL,
        {"files": ["uno.pdf"]},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    examiner_client.post(
        BATCH_URL,
        {"files": ["dos.pdf"]},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    )
    response = examiner_client.get(BATCH_URL)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list) and len(body) == 2
    assert all(
        set(item) == {"id", "total", "processed", "failed", "status", "createdAt", "items"}
        for item in body
    )
    assert body[0]["createdAt"] >= body[1]["createdAt"]  # orden createdAt desc


def test_batch_404_inexistente(examiner_client: APIClient) -> None:
    response = examiner_client.get(f"{BATCH_URL}/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_batch_procesamiento_idempotente(examiner_client: APIClient) -> None:
    """Re-lanzar la tarea sobre un lote COMPLETED no duplica exámenes."""
    from apps.batch.models import BatchJob
    from apps.batch.tasks import process_batch
    from apps.exams.models import Exam

    batch_id = examiner_client.post(
        BATCH_URL,
        {"files": ["a.pdf", "b.pdf"]},
        format="json",
        headers={"Idempotency-Key": _idem_key()},
    ).json()["batchId"]
    total_antes = Exam.objects.count()
    process_batch(str(batch_id))  # re-ejecución directa
    assert Exam.objects.count() == total_antes
    job = BatchJob.objects.get(pk=batch_id)
    assert job.processed_files == 2
