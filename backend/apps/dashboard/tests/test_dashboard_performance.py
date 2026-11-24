"""Pruebas de rendimiento del dashboard contra volumen de 200 000 expedientes.

RNF1/RNF03: la agregación server-side debe responder la primera llamada (sin
cache) en < 2 s y la segunda (cache caliente) en < 100 ms. La siembra usa
``bulk_create`` en bloques con distribución determinista de estados/clases
(no dispara señales ``post_save`` y evita materializar 200k objetos a la vez).

Ajuste opcional: ``OCPI_DASHBOARD_PERF_ROWS`` (por defecto 200000; un CI más
lento puede bajarlo a 50000 manteniendo las mismas aserciones de latencia).
"""

import os
import time
from datetime import timedelta
from typing import Any, cast

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.decisions.models import Decision
from apps.exams.models import Applicant, Exam, ExamStatus

pytestmark = [pytest.mark.django_db, pytest.mark.slow]

SUMMARY_URL = "/api/v1/dashboard/summary"

_ROWS = int(os.environ.get("OCPI_DASHBOARD_PERF_ROWS", "200000"))
_CHUNK = 10_000
_BULK_BATCH = 5_000

# Ciclo determinista de estados: 2/8 pendientes, 1/8 en análisis, 3/8 resueltos.
_CYCLE = (
    ExamStatus.PENDING,
    ExamStatus.QUEUED,
    ExamStatus.IN_ANALYSIS,
    ExamStatus.AI_COMPLETED,
    ExamStatus.IN_REVIEW,
    ExamStatus.APPROVED,
    ExamStatus.REJECTED,
    ExamStatus.OBSERVED,
)
_RESOLVED = {ExamStatus.APPROVED, ExamStatus.REJECTED, ExamStatus.OBSERVED}


def _seed_200k() -> dict[str, int]:
    """Siembra masiva determinista; devuelve los conteos esperados por estado."""
    from apps.exams.tests.factories import ApplicantFactory

    applicant = cast(Applicant, ApplicantFactory())
    # Ventana semanal: 12 semanas. El ancla correcta es el lunes de la semana
    # actual menos 11 semanas (window_start); repartir offsets sobre
    # [window_start, today] garantiza inclusión sin importar el día de la semana.
    today = timezone.localdate()
    current_monday = today - timedelta(days=today.weekday())
    window_start = current_monday - timedelta(weeks=11)
    span_days = (today - window_start).days + 1
    expected: dict[str, int] = {"pending": 0, "in_analysis": 0}
    resolved_pks: list[str] = []

    for start in range(0, _ROWS, _CHUNK):
        batch: list[Exam] = []
        for i in range(start, min(start + _CHUNK, _ROWS)):
            status = _CYCLE[i % len(_CYCLE)]
            if status in (ExamStatus.PENDING, ExamStatus.QUEUED):
                expected["pending"] += 1
            elif status == ExamStatus.IN_ANALYSIS:
                expected["in_analysis"] += 1
            # Confianza en ~1/3 de los casos; <70 cuando (i % 30) en {0, 3}.
            confidence = float(65 + (i % 30)) if i % 3 == 0 else None
            exam = Exam(
                file_number=f"OS-PERF-{i:07d}",
                trademark_name=f"MARCA PERF {i}",
                applicant_id=applicant.pk,
                niza_class=(i % 45) + 1,
                status=status,
                ai_confidence=confidence,
                filed_at=window_start + timedelta(days=i % span_days),
            )
            batch.append(exam)
            if status in _RESOLVED and i % 10 == 0:
                resolved_pks.append(str(exam.pk))
        Exam.objects.bulk_create(batch, batch_size=_BULK_BATCH)
        del batch

    # Decisiones para el promedio de resolución (subconjunto acotado: ~ROWS/80).
    Decision.objects.bulk_create(
        [Decision(exam_id=pk, decision="ACCEPT") for pk in resolved_pks],
        batch_size=_BULK_BATCH,
    )
    return expected


def test_dashboard_summary_performance_200k(
    examiner_client: APIClient, django_assert_max_num_queries: Any
) -> None:
    """Primera llamada (sin cache) < 2 s; segunda (cache) < 100 ms; 200k filas."""
    expected = _seed_200k()

    cache.clear()
    with django_assert_max_num_queries(10):
        started = time.perf_counter()
        first = examiner_client.get(SUMMARY_URL)
        cold_seconds = time.perf_counter() - started

    assert first.status_code == 200, first.content
    assert cold_seconds < 2.0, f"primera llamada sin cache tomó {cold_seconds:.3f}s"

    started = time.perf_counter()
    second = examiner_client.get(SUMMARY_URL)
    warm_seconds = time.perf_counter() - started
    assert second.status_code == 200
    assert warm_seconds < 0.1, f"segunda llamada con cache tomó {warm_seconds:.3f}s"

    data = second.json()["data"]
    assert first.json()["data"] == data  # cache devuelve el payload idéntico

    # Correctitud sobre el volumen: totales exactos del ciclo determinista.
    assert data["totalPending"] == expected["pending"]
    assert data["totalInAnalysis"] == expected["in_analysis"]
    assert data["totalLowConfidence"] > 0

    # Serie semanal cubre toda la ventana (todas las presentadas caen en 12 semanas).
    assert len(data["weeklySeries"]) == 12
    assert sum(p["count"] for p in data["weeklySeries"]) == _ROWS

    # Top de clases: la clase 1 (residuo 0 del ciclo i % 45) es la más frecuente.
    top = data["byNizaClass"]
    assert len(top) == 10
    assert top[0]["class"] == 1
    assert top[0]["count"] == (_ROWS + 45 - 1) // 45
