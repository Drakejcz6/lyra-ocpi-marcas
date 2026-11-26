"""Pruebas de throttling de /batch (hallazgo P2.1).

Scope `batch` = 5/h por cliente: la subida por lotes dispara el pipeline
completo (exámenes + análisis IA); sin límite, un script mal escrito podría
saturar el worker. El GET del histórico NO consume la cuota (MethodScopedRateThrottle,
ver apps/common/tests/test_throttling.py).
"""

import uuid

import pytest
from rest_framework.test import APIClient

from apps.common.tests.throttle_helpers import rates

pytestmark = pytest.mark.django_db

BATCH_URL = "/api/v1/batch"


def _idem_key() -> str:
    return str(uuid.uuid4())


def test_batch_throttled(examiner_client: APIClient) -> None:
    """El 6.º POST /batch en la misma hora -> 429 Throttled del contrato."""
    with rates(batch="5/hour"):
        for i in range(5):
            response = examiner_client.post(
                BATCH_URL,
                {"files": [f"solicitud-{i}.pdf"]},
                format="json",
                headers={"Idempotency-Key": _idem_key()},
            )
            assert response.status_code == 201

        sexto = examiner_client.post(
            BATCH_URL,
            {"files": ["solicitud-6.pdf"]},
            format="json",
            headers={"Idempotency-Key": _idem_key()},
        )
    assert sexto.status_code == 429
    body = sexto.json()
    assert body["message"]
    # El lote bloqueado NO se creó (throttle corre antes del handler).
    assert examiner_client.get(BATCH_URL).json() != []


def test_batch_throttled_no_repite_procesamiento(examiner_client: APIClient) -> None:
    """El 429 no crea BatchJob: el conteo de lotes no cambia tras el rechazo."""
    from apps.batch.models import BatchJob

    with rates(batch="1/hour"):
        examiner_client.post(
            BATCH_URL,
            {"files": ["unico.pdf"]},
            format="json",
            headers={"Idempotency-Key": _idem_key()},
        )
        assert BatchJob.objects.count() == 1

        rechazado = examiner_client.post(
            BATCH_URL,
            {"files": ["otro.pdf"]},
            format="json",
            headers={"Idempotency-Key": _idem_key()},
        )
    assert rechazado.status_code == 429
    assert BatchJob.objects.count() == 1
