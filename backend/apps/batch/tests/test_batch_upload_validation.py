"""Pruebas de validación de magic bytes en POST /batch (hallazgo P2.3).

La vía multipart transporta archivos reales: BatchUploadSerializer aplica
validate_upload_file (libmagic + coherencia extensión/MIME + tamaño) y rechaza
con 400 INVALID_FILE_TYPE (o VALIDATION por tamaño) sin crear BatchJob.
"""

import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

BATCH_URL = "/api/v1/batch"

_MIN_PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
_MIN_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01" b"\x08\x02\x00\x00\x00"
)
_EXE = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff" * 4


def _key() -> str:
    """Clave Idempotency-Key nueva por llamada (obligatoria en POST /batch)."""
    return str(uuid.uuid4())


def test_upload_pdf_valid(examiner_client: APIClient) -> None:
    """PDF real por multipart -> 201 {batchId}; el lote se procesa completo."""
    response = examiner_client.post(
        BATCH_URL,
        {"files": [SimpleUploadedFile("solicitud.pdf", _MIN_PDF, content_type="application/pdf")]},
        format="multipart",
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 201
    batch_id = response.json()["batchId"]
    status = examiner_client.get(f"{BATCH_URL}/{batch_id}")
    assert status.status_code == 200
    assert status.json()["status"] == "COMPLETED"
    assert status.json()["items"][0]["status"] == "DONE"


def test_upload_exe_disguised_as_pdf_rejected(examiner_client: APIClient) -> None:
    """Ejecutable Windows rotulado application/pdf -> 400 INVALID_FILE_TYPE.

    El Content-Type es auto-declarado: la defensa real es el magic bytes
    (libmagic detecta application/x-dosexec). NO se crea BatchJob.
    """
    response = examiner_client.post(
        BATCH_URL,
        {"files": [SimpleUploadedFile("trojan.pdf", _EXE, content_type="application/pdf")]},
        format="multipart",
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "INVALID_FILE_TYPE"
    assert body["message"]

    from apps.batch.models import BatchJob

    assert BatchJob.objects.count() == 0


def test_upload_oversize_rejected(examiner_client: APIClient) -> None:
    """Archivo sobre UPLOAD_MAX_MB (override a 1 MB) -> 400 VALIDATION."""
    grande = _MIN_PDF + b"\n%" * (1024 * 1024 + 64)
    with override_settings(UPLOAD_MAX_MB=1):
        response = examiner_client.post(
            BATCH_URL,
            {"files": [SimpleUploadedFile("grande.pdf", grande, content_type="application/pdf")]},
            format="multipart",
            headers={"Idempotency-Key": _key()},
        )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION"
    assert "1 MB" in body["message"]


def test_upload_corrupt_pdf_rejected(examiner_client: APIClient) -> None:
    """Binario corrupto con nombre .pdf (sin firma %PDF-) -> 400 INVALID_FILE_TYPE."""
    corrupto = bytes(range(256)) * 4
    response = examiner_client.post(
        BATCH_URL,
        {"files": [SimpleUploadedFile("danado.pdf", corrupto, content_type="application/pdf")]},
        format="multipart",
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_FILE_TYPE"

    from apps.batch.models import BatchJob

    assert BatchJob.objects.count() == 0


def test_upload_png_renombrado_a_pdf_rejected(examiner_client: APIClient) -> None:
    """PNG (contenido permitido) con extensión .pdf: incoherencia -> rechazo."""
    response = examiner_client.post(
        BATCH_URL,
        {"files": [SimpleUploadedFile("imagen.pdf", _MIN_PNG, content_type="application/pdf")]},
        format="multipart",
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_FILE_TYPE"
    assert "extensión" in response.json()["message"]


def test_upload_json_con_nombres_no_aplica_magic_bytes(examiner_client: APIClient) -> None:
    """La vía JSON {files: [names]} (pipeline stub) conserva su semántica.

    No transporta bytes: solo aplica la lista blanca de extensiones. Este
    comportamiento ya estaba cubierto por test_batch.py; aquí se fija el
    límite de la validación de magic bytes a la vía multipart.
    """
    response = examiner_client.post(
        BATCH_URL,
        {"files": ["solicitud-cafe.pdf"]},
        format="json",
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 201
