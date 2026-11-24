"""Pruebas del endpoint GET /api/v1/dashboard/summary (contrato + cache + RBAC)."""

from datetime import date, timedelta
from typing import Any, cast

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.jobs import create_job
from apps.decisions.models import Decision
from apps.exams.models import Exam, ExamStatus
from apps.exams.tasks import run_analysis

pytestmark = pytest.mark.django_db

SUMMARY_URL = "/api/v1/dashboard/summary"

ENVELOPE_KEYS = {
    "totalPending",
    "totalInAnalysis",
    "totalLowConfidence",
    "avgResolutionTimeSeconds",
    "weeklySeries",
    "byNizaClass",
    "lastUpdated",
}


@pytest.fixture(autouse=True)
def _isolated_cache() -> Any:
    """Aísla el cache LocMem entre tests (el singleton vive en el proceso)."""
    cache.clear()
    yield
    cache.clear()


def _summary(client: APIClient) -> dict[str, Any]:
    """GET del resumen con el sobre {data: ...} ya desenvuelto."""
    response = client.get(SUMMARY_URL)
    assert response.status_code == 200, response.content
    body = cast(dict[str, Any], response.json())
    return cast(dict[str, Any], body["data"])


def _iso_week_label(day: date) -> str:
    """Etiqueta ISO-8601 construida de forma independiente al selector."""
    iso_year, iso_week, _ = day.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def test_dashboard_summary_empty(examiner_client: APIClient) -> None:
    """Sin exámenes: métricas en cero y series vacías."""
    data = _summary(examiner_client)
    assert data["totalPending"] == 0
    assert data["totalInAnalysis"] == 0
    assert data["totalLowConfidence"] == 0
    assert data["avgResolutionTimeSeconds"] == 0.0
    assert data["weeklySeries"] == []
    assert data["byNizaClass"] == []
    assert data["lastUpdated"]  # ISO8601 presente


def test_dashboard_summary_contract_shape(examiner_client: APIClient, exam: Exam) -> None:
    """El sobre {data: ...} respeta las claves exactas del contrato."""
    response = examiner_client.get(SUMMARY_URL)
    body = cast(dict[str, Any], response.json())
    assert set(body) == {"data"}
    data = cast(dict[str, Any], body["data"])
    assert set(data) == ENVELOPE_KEYS
    for point in cast(list[dict[str, Any]], data["weeklySeries"]):
        assert set(point) == {"week", "count"}
    for point in cast(list[dict[str, Any]], data["byNizaClass"]):
        assert set(point) == {"class", "count"}


def test_dashboard_summary_correctness(examiner_client: APIClient) -> None:
    """5 exámenes en estados variados y confianzas 65/75/95: todos los conteos."""
    from apps.exams.tests.factories import ExamFactory

    now = timezone.now()
    ExamFactory(status=ExamStatus.PENDING, niza_class=25)  # pendiente
    ExamFactory(status=ExamStatus.QUEUED, niza_class=25)  # pendiente (en cola)
    ExamFactory(status=ExamStatus.IN_ANALYSIS, ai_confidence=75.0, niza_class=25)
    ExamFactory(status=ExamStatus.AI_COMPLETED, ai_confidence=65.0, niza_class=30)
    resolved = cast(
        Exam,
        ExamFactory(
            status=ExamStatus.APPROVED, ai_confidence=95.0, niza_class=3, filed_at=now.date()
        ),
    )
    Decision.objects.create(exam=resolved, decision="ACCEPT")
    # Resolución determinista: creado T-2d y decidido a las +2 h -> 7200 s.
    decided_at = now - timedelta(days=2)
    Decision.objects.filter(exam=resolved).update(timestamp=decided_at + timedelta(hours=2))
    Exam.objects.filter(pk=resolved.pk).update(created_at=decided_at)

    data = _summary(examiner_client)
    assert data["totalPending"] == 2  # PENDING + QUEUED (paridad con el mock)
    assert data["totalInAnalysis"] == 1
    assert data["totalLowConfidence"] == 1  # 65 < 70 (75 y 95 no)
    assert data["avgResolutionTimeSeconds"] == 7200.0

    # Serie semanal: 12 semanas, semana actual con 1 presentación (hoy).
    weekly = {p["week"]: p["count"] for p in cast(list[dict[str, Any]], data["weeklySeries"])}
    assert len(cast(list[Any], data["weeklySeries"])) == 12
    assert weekly[_iso_week_label(timezone.localdate())] == 1

    # Top de clases: 25 con 3, luego 3 y 30 con 1 (orden count desc, clase asc).
    assert data["byNizaClass"] == [
        {"class": 25, "count": 3},
        {"class": 3, "count": 1},
        {"class": 30, "count": 1},
    ]


def test_dashboard_summary_cache(
    examiner_client: APIClient, django_assert_num_queries: Any
) -> None:
    """Dos llamadas seguidas: la segunda no ejecuta NINGUNA query (hit de cache)."""
    from apps.exams.tests.factories import ExamFactory

    ExamFactory(status=ExamStatus.PENDING)

    with CaptureQueriesContext(connection) as capture:
        first = examiner_client.get(SUMMARY_URL)
    assert first.status_code == 200
    assert len(capture.captured_queries) >= 3  # la primera llamada agrega en SQL

    second = examiner_client.get(SUMMARY_URL)
    with django_assert_num_queries(0):
        third = examiner_client.get(SUMMARY_URL)
    assert first.json() == second.json() == third.json()


def test_dashboard_summary_invalidation_on_status_change(examiner_client: APIClient) -> None:
    """Cambiar el estado de un Exam invalida el cache y refleja el nuevo valor."""
    from apps.exams.tests.factories import ExamFactory

    persisted = cast(Exam, ExamFactory(status=ExamStatus.PENDING))
    assert _summary(examiner_client)["totalPending"] == 1

    persisted.status = ExamStatus.APPROVED
    persisted.save(update_fields=["status", "updated_at"])  # dispara post_save

    data = _summary(examiner_client)
    assert data["totalPending"] == 0


def test_dashboard_summary_invalidation_on_run_analysis(
    examiner_client: APIClient, exam: Exam
) -> None:
    """Al completarse run_analysis el panel refleja el estado post-análisis."""
    assert _summary(examiner_client)["totalPending"] == 1

    run_analysis(str(exam.pk), create_job("Análisis de prueba"))

    data = _summary(examiner_client)
    assert data["totalPending"] == 0  # el examen quedó AI_COMPLETED
    assert data["totalInAnalysis"] == 0


@pytest.mark.parametrize("role_fixture", ["examiner_client", "supervisor_client", "admin_client"])
def test_dashboard_summary_rbac(
    role_fixture: str, api_client: APIClient, request: pytest.FixtureRequest
) -> None:
    """Examinador, supervisor y admin acceden; anónimo recibe 401 UNAUTHORIZED."""
    client = cast(APIClient, request.getfixturevalue(role_fixture))
    response = client.get(SUMMARY_URL)
    assert response.status_code == 200, response.content
    assert set(cast(dict[str, Any], response.json())) == {"data"}

    anonymous = api_client.get(SUMMARY_URL)
    assert anonymous.status_code == 401
    body = cast(dict[str, Any], anonymous.json())
    assert body["code"] == "UNAUTHORIZED"
