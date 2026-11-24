"""Pruebas de concurrencia del análisis de IA (hallazgo análisis duplicado).

- POST /analysis simultáneos: candado SETNX `analysis:{exam_id}` (TTL 600 s)
  -> un 200 con jobId y un 409 ANALYSIS_IN_PROGRESS; nunca dos análisis.
- run_analysis invocado en paralelo (reenvío acks_late / doble enqueue):
  el que no obtiene el candado se omite sin ejecutar nada.
"""

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.common.jobs import create_job
from apps.common.locks import acquire_lock, release_lock
from apps.common.tests.concurrency import make_client, post_concurrent, run_threads
from apps.exams.models import Exam, ExamStatus

pytestmark = pytest.mark.django_db(transaction=True)

ANALYSIS_URL = "/api/v1/exams/{exam_id}/analysis"


def test_concurrent_analysis_locked(
    examiner_user: User, supervisor_user: User, exam: Exam, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dos POST /analysis simultáneos -> uno encola, otro 409 ANALYSIS_IN_PROGRESS."""
    # La tarea no corre (eager): el análisis queda "en curso" y el candado vivo,
    # que es exactamente la ventana que la prueba quiere reproducir.
    monkeypatch.setattr("apps.exams.tasks.run_analysis.delay", lambda *args, **kwargs: None)
    url = ANALYSIS_URL.format(exam_id=exam.pk)
    outcomes: list[tuple[int, dict]] = []

    def iniciar(user: User) -> None:
        client = make_client(user)
        response = post_concurrent(client, url)
        outcomes.append((response.status_code, response.json()))

    run_threads([lambda: iniciar(examiner_user), lambda: iniciar(supervisor_user)])

    codes = sorted(code for code, _ in outcomes)
    assert codes == [200, 409], f"Outcomes inesperados: {outcomes}"
    loser = outcomes[[code for code, _ in outcomes].index(409)][1]
    assert loser["code"] == "CONFLICT"
    assert loser["details"]["reason"] == "ANALYSIS_IN_PROGRESS"

    # Un único arranque: un evento de auditoría y el examen quedó IN_ANALYSIS.
    exam.refresh_from_db()
    assert exam.status == ExamStatus.IN_ANALYSIS
    assert (
        AuditEvent.objects.filter(resource_id=str(exam.pk), action="ANALYSIS_STARTED").count() == 1
    )


def test_run_analysis_omite_ejecucion_duplicada(exam: Exam) -> None:
    """Un run_analysis sin candado disponible no ejecuta nada (reenvío del worker)."""
    from apps.exams.tasks import run_analysis

    token = acquire_lock(f"analysis:{exam.pk}", 600)  # otro proceso "ejecuta"
    assert token is not None
    try:
        job_id = create_job("Análisis duplicado")
        result: Any = run_analysis(str(exam.pk), job_id)  # invocación directa (sin token)
        assert result is None
        exam.refresh_from_db()
        assert exam.status == ExamStatus.PENDING  # intacto: nada se ejecutó
        assert not AuditEvent.objects.filter(
            resource_id=str(exam.pk), action="ANALYSIS_COMPLETED"
        ).exists()
    finally:
        release_lock(f"analysis:{exam.pk}", token)


def test_run_analysis_liberar_candado_tras_ejecucion(analyzed_exam: Exam) -> None:
    """Tras el análisis completo el candado `analysis:{id}` queda liberado.

    Se verifica por observable: el candado puede readquirirse de nuevo.
    """
    analyzed_exam.refresh_from_db()
    assert analyzed_exam.status == ExamStatus.AI_COMPLETED
    token = acquire_lock(f"analysis:{analyzed_exam.pk}", 60)
    assert token is not None
    release_lock(f"analysis:{analyzed_exam.pk}", token)


def test_reanalisis_permitido_tras_completar(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """Re-analizar un examen AI_COMPLETED es legítimo: el candado ya está libre."""
    response = examiner_client.post(
        ANALYSIS_URL.format(exam_id=analyzed_exam.pk),
        headers={"Idempotency-Key": "reanalyse-uuid"},
    )
    assert response.status_code == 200
    assert "jobId" in response.json()
