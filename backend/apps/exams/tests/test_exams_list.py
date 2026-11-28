"""Pruebas de GET /exams: filtros del contrato, orden y paginación."""

from datetime import timedelta
from typing import cast

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.exams.models import Exam
from apps.exams.tests.factories import ExamFactory

pytestmark = pytest.mark.django_db

EXAMS_URL = "/api/v1/exams"

SUMMARY_KEYS = {
    "id",
    "fileNumber",
    "trademarkName",
    "signType",
    "applicantName",
    "nizaClass",
    "status",
    "aiConfidence",
    "filedAt",
    "updatedAt",
    "assignedTo",
}


def _make_exams() -> list[Exam]:
    """Crea exámenes con estados/clases/fechas distintas para los filtros."""
    hoy = timezone.now().date()
    data = [
        ("OS-2025-0001", "ALPHA LAB", "PENDING", 25, 77.0, hoy - timedelta(days=30)),
        ("OS-2025-0002", "BETA CAFE", "AI_COMPLETED", 30, 92.5, hoy - timedelta(days=10)),
        ("OS-2025-0003", "GAMMA CAFE", "APPROVED", 30, 55.0, hoy - timedelta(days=5)),
        ("OS-2025-0004", "DELTA SOL", "REJECTED", 33, 83.0, hoy - timedelta(days=1)),
    ]
    exams: list[Exam] = []
    for file_number, name, status, klass, confidence, filed in data:
        exams.append(
            cast(
                Exam,
                ExamFactory(
                    file_number=file_number,
                    trademark_name=name,
                    status=status,
                    niza_class=klass,
                    ai_confidence=confidence,
                    filed_at=filed,
                    products=[("Producto", klass)],
                ),
            )
        )
    return exams


def test_lista_paginada_con_claves_camel_case(examiner_client: APIClient) -> None:
    """GET /exams -> {count, next, previous, results:[ExamSummary camelCase]}."""
    _make_exams()
    response = examiner_client.get(EXAMS_URL)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"count", "next", "previous", "results"}
    assert body["count"] == 4
    first = body["results"][0]
    assert set(first) == SUMMARY_KEYS
    assert first["aiConfidence"] in (77.0, 92.5, 55.0, 83.0)


def test_filtro_por_status(examiner_client: APIClient) -> None:
    _make_exams()
    response = examiner_client.get(EXAMS_URL, {"status": "APPROVED"})
    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 1
    assert results[0]["status"] == "APPROVED"


def test_filtro_search_por_marca_y_expediente(examiner_client: APIClient) -> None:
    _make_exams()
    by_name = examiner_client.get(EXAMS_URL, {"search": "BETA CAFE"}).json()["results"]
    assert len(by_name) == 1
    assert by_name[0]["fileNumber"] == "OS-2025-0002"

    by_number = examiner_client.get(EXAMS_URL, {"search": "0004"}).json()["results"]
    assert len(by_number) == 1
    assert by_number[0]["trademarkName"] == "DELTA SOL"


def test_filtro_niza_class_camel_case(examiner_client: APIClient) -> None:
    """El parámetro del contrato es nizaClass (camelCase)."""
    _make_exams()
    response = examiner_client.get(EXAMS_URL, {"nizaClass": 30})
    results = response.json()["results"]
    assert len(results) == 2
    assert all(item["nizaClass"] == 30 for item in results)


def test_filtro_confidence_low_medium_high(examiner_client: APIClient) -> None:
    _make_exams()
    low = examiner_client.get(EXAMS_URL, {"confidence": "low"}).json()["results"]
    assert [item["trademarkName"] for item in low] == ["GAMMA CAFE"]
    medium = examiner_client.get(EXAMS_URL, {"confidence": "medium"}).json()["results"]
    assert {item["trademarkName"] for item in medium} == {"ALPHA LAB", "DELTA SOL"}
    high = examiner_client.get(EXAMS_URL, {"confidence": "high"}).json()["results"]
    assert [item["trademarkName"] for item in high] == ["BETA CAFE"]
    # 'all' no filtra nada
    all_rows = examiner_client.get(EXAMS_URL, {"confidence": "all"}).json()["results"]
    assert len(all_rows) == 4


def test_filtro_date_from(examiner_client: APIClient) -> None:
    _make_exams()
    desde = timezone.now().date() - timedelta(days=6)
    response = examiner_client.get(EXAMS_URL, {"dateFrom": desde.isoformat()})
    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_filtro_date_from_invalido_400(examiner_client: APIClient) -> None:
    _make_exams()
    response = examiner_client.get(EXAMS_URL, {"dateFrom": "31/31/2025"})
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION"


@pytest.mark.parametrize(
    "ordering,esperado",
    [
        ("-filedAt", ["DELTA SOL", "GAMMA CAFE", "BETA CAFE", "ALPHA LAB"]),
        ("filedAt", ["ALPHA LAB", "BETA CAFE", "GAMMA CAFE", "DELTA SOL"]),
        ("aiConfidence", ["GAMMA CAFE", "ALPHA LAB", "DELTA SOL", "BETA CAFE"]),
        ("trademarkName", ["ALPHA LAB", "BETA CAFE", "DELTA SOL", "GAMMA CAFE"]),
    ],
)
def test_ordering_camel_case(
    examiner_client: APIClient, ordering: str, esperado: list[str]
) -> None:
    _make_exams()
    response = examiner_client.get(EXAMS_URL, {"ordering": ordering})
    results = response.json()["results"]
    assert [item["trademarkName"] for item in results] == esperado


def test_ordering_desconocido_cae_al_default(examiner_client: APIClient) -> None:
    _make_exams()
    response = examiner_client.get(EXAMS_URL, {"ordering": "campo_inexistente"})
    assert response.status_code == 200


def test_paginacion_page_y_page_size(examiner_client: APIClient) -> None:
    _make_exams()
    response = examiner_client.get(EXAMS_URL, {"page": 1, "pageSize": 2})
    body = response.json()
    assert body["count"] == 4
    assert len(body["results"]) == 2
    assert body["next"] is not None
