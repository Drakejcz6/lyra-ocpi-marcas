"""Pruebas de los mecanismos de throttling transversales (hallazgo P2.1).

- MethodScopedRateThrottle: el GET de /batch (histórico) no consume la cuota
  de subida del POST (una ruta, dos verbos).
- Scope `jobs`: el polling cada 2 s del frontend no agota la cuota global
  `user` (200/h) — sin este carve-out el progreso de análisis dejaría de
  verse tras unas docenas de peticiones.
"""

import pytest
from rest_framework.test import APIClient

from apps.common.tests.throttle_helpers import rates

pytestmark = pytest.mark.django_db

BATCH_URL = "/api/v1/batch"
JOBS_URL = "/api/v1/jobs"
EXAMS_URL = "/api/v1/exams"


def _idem_key() -> str:
    import uuid

    return str(uuid.uuid4())


def test_batch_get_no_consume_cuota_de_subida(examiner_client: APIClient) -> None:
    """GET /batch (histórico) responde 200 aunque el scope batch esté agotado."""
    with rates(batch="1/hour"):
        primera = examiner_client.post(
            BATCH_URL,
            {"files": ["uno.pdf"]},
            format="json",
            headers={"Idempotency-Key": _idem_key()},
        )
        assert primera.status_code == 201

        # El POST agotó la cuota (1/h), pero el GET de lectura no la comparte.
        listado = examiner_client.get(BATCH_URL)
        assert listado.status_code == 200

        segundo = examiner_client.post(
            BATCH_URL,
            {"files": ["dos.pdf"]},
            format="json",
            headers={"Idempotency-Key": _idem_key()},
        )
        assert segundo.status_code == 429
        assert segundo.json()["message"]


def test_batch_post_throttled_a_partir_del_limite(examiner_client: APIClient) -> None:
    """6 POST /batch con límite 5/hour -> el sexto responde 429."""
    with rates(batch="5/hour"):
        codes = []
        for i in range(5):
            response = examiner_client.post(
                BATCH_URL,
                {"files": [f"doc{i}.pdf"]},
                format="json",
                headers={"Idempotency-Key": _idem_key()},
            )
            codes.append(response.status_code)
        assert codes == [201, 201, 201, 201, 201]

        sexto = examiner_client.post(
            BATCH_URL,
            {"files": ["doc5.pdf"]},
            format="json",
            headers={"Idempotency-Key": _idem_key()},
        )
    assert sexto.status_code == 429
    assert "Demasiadas solicitudes" in sexto.json()["message"]


def test_jobs_polling_no_agota_cuota_user(examiner_client: APIClient) -> None:
    """El polling de /jobs/{id} usa el scope `jobs`, no el global `user`.

    Con user=1/min, un endpoint normal responde 429 a la segunda petición;
    el polling de jobs sigue en 200 porque tiene scope propio (300/min).
    """
    from apps.common.jobs import create_job

    job_id = create_job("Prueba de polling")

    with rates(user="1/min", jobs="10000/min"):
        # Contraste: endpoint normal con cuota global `user`.
        assert examiner_client.get(EXAMS_URL).status_code == 200
        assert examiner_client.get(EXAMS_URL).status_code == 429

        # El polling NO pasa por la cuota `user`.
        for _ in range(5):
            response = examiner_client.get(f"{JOBS_URL}/{job_id}")
            assert response.status_code == 200
            assert response.json()["jobId"] == job_id
