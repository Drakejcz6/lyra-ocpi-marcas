"""Pruebas de idempotencia (hallazgo 2): replay, conflicto, clave ausente y fallback.

Vehículo: POST /exams/{id}/decision (header obligatorio). Los tests replican
los reintentos de red reales: misma clave + mismo cuerpo -> respuesta original;
misma clave + cuerpo distinto -> 409 IDEMPOTENCY_CONFLICT.
"""

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.decisions.models import Decision
from apps.exams.models import Exam

pytestmark = pytest.mark.django_db

DECISION_URL = "/api/v1/exams/{exam_id}/decision"


def test_idempotency_replay_same_body(
    examiner_client: APIClient, analyzed_exam: Exam, idempotency_key: str
) -> None:
    """Dos POST idénticos con la misma clave -> el segundo es replay y no duplica."""
    payload = {"decision": "accept"}
    url = DECISION_URL.format(exam_id=analyzed_exam.pk)

    first = examiner_client.post(
        url, payload, format="json", headers={"Idempotency-Key": idempotency_key}
    )
    assert first.status_code == 200
    assert first.json() == {"ok": True}
    assert "X-Idempotent-Replay" not in first.headers

    second = examiner_client.post(
        url, payload, format="json", headers={"Idempotency-Key": idempotency_key}
    )
    assert second.status_code == 200
    assert second.headers.get("X-Idempotent-Replay") == "true"
    assert second.json() == {"ok": True}

    # Una sola decisión persistida pese a los dos envíos.
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1


def test_idempotency_conflict_different_body(
    examiner_client: APIClient, analyzed_exam: Exam, idempotency_key: str
) -> None:
    """La misma clave con un cuerpo distinto -> 409 IDEMPOTENCY_CONFLICT."""
    url = DECISION_URL.format(exam_id=analyzed_exam.pk)
    headers = {"Idempotency-Key": idempotency_key}

    first = examiner_client.post(url, {"decision": "accept"}, format="json", headers=headers)
    assert first.status_code == 200

    conflict = examiner_client.post(
        url,
        {"decision": "reject", "justification": "Cuerpo distinto con la misma clave."},
        format="json",
        headers=headers,
    )
    assert conflict.status_code == 409
    body = conflict.json()
    assert body["code"] == "IDEMPOTENCY_CONFLICT"
    assert body["message"]
    # La primera operación se mantiene intacta: nada del segundo intento aplica.
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1
    assert Decision.objects.get(exam=analyzed_exam).decision == "ACCEPT"


def test_idempotency_missing_key(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """POST /decision sin header -> 400 IDEMPOTENCY_KEY_REQUIRED."""
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk), {"decision": "accept"}, format="json"
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert Decision.objects.filter(exam=analyzed_exam).count() == 0


def test_idempotency_optional_en_analysis(examiner_client: APIClient, exam: Exam) -> None:
    """POST /analysis acepta header opcional: sin clave funciona como siempre."""
    response = examiner_client.post(f"/api/v1/exams/{exam.pk}/analysis")
    assert response.status_code == 200
    assert "jobId" in response.json()


def test_idempotency_disabled_via_setting(
    examiner_client: APIClient, analyzed_exam: Exam, settings: Any
) -> None:
    """Con IDEMPOTENCY_ENABLED=False el endpoint vuelve al comportamiento previo."""
    settings.IDEMPOTENCY_ENABLED = False
    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk), {"decision": "accept"}, format="json"
    )
    assert response.status_code == 200
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1


def test_idempotency_fallback_cache_caida(
    examiner_client: APIClient,
    analyzed_exam: Exam,
    idempotency_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Con la cache caída la operación se ejecuta sin idempotencia (degradado)."""
    from apps.common import idempotency as idem_module

    def redis_down(key: str) -> Any:
        raise ConnectionError("Redis caído (simulado)")

    monkeypatch.setattr(idem_module, "cache_get_safe", redis_down)
    monkeypatch.setattr(idem_module, "cache_set_safe", redis_down)

    response = examiner_client.post(
        DECISION_URL.format(exam_id=analyzed_exam.pk),
        {"decision": "accept"},
        format="json",
        headers={"Idempotency-Key": idempotency_key},
    )
    assert response.status_code == 200
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1


def test_idempotency_cuerpo_multipart_canonico(
    examiner_client: APIClient, idempotency_key: str
) -> None:
    """El mismo lote multipart con la misma clave -> replay (canonicalización estable).

    Cada POST construye un archivo NUEVO con igual nombre y contenido: el
    stream de SimpleUploadedFile se consume al serializar la petición.
    """
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.batch.models import BatchJob

    def nuevo_upload() -> SimpleUploadedFile:
        return SimpleUploadedFile("marca-a.pdf", b"%PDF-1.4", content_type="application/pdf")

    headers = {"Idempotency-Key": idempotency_key}

    first = examiner_client.post(
        "/api/v1/batch", {"files": nuevo_upload()}, format="multipart", headers=headers
    )
    assert first.status_code == 201
    second = examiner_client.post(
        "/api/v1/batch", {"files": nuevo_upload()}, format="multipart", headers=headers
    )
    assert second.status_code == 201
    assert second.headers.get("X-Idempotent-Replay") == "true"
    assert second.json() == first.json()
    assert BatchJob.objects.count() == 1


def test_idempotency_clave_reusada_por_otro_usuario(
    examiner_client: APIClient, supervisor_client: APIClient, analyzed_exam: Exam
) -> None:
    """La MISMA clave de otro usuario -> 409 IDEMPOTENCY_CONFLICT.

    El hash incluye user_id: reusar una clave ajena es uso indebido (no es un
    reintento legítimo) y se rechaza antes de tocar la lógica de negocio.
    """
    url = DECISION_URL.format(exam_id=analyzed_exam.pk)
    headers = {"Idempotency-Key": "clave-compartida-uuid"}

    first = examiner_client.post(url, {"decision": "accept"}, format="json", headers=headers)
    assert first.status_code == 200

    conflict = supervisor_client.post(url, {"decision": "accept"}, format="json", headers=headers)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    assert Decision.objects.filter(exam=analyzed_exam).count() == 1
