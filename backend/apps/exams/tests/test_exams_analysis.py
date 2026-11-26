"""Pruebas del flujo de análisis de IA: POST /analysis, job, idempotencia y tabs."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.jobs import create_job
from apps.exams.models import Exam
from apps.exams.tasks import run_analysis

pytestmark = pytest.mark.django_db

ANALYSIS_URL = "/api/v1/exams/{exam_id}/analysis"
JOB_URL = "/api/v1/jobs/{job_id}"

# Tabs del panel de examen (contrato del frontend).
TABS = {
    "interferences": "/api/v1/exams/{exam_id}/interferences",
    "niza": "/api/v1/exams/{exam_id}/niza-validation",
    "distinctiveness": "/api/v1/exams/{exam_id}/distinctiveness",
    "power": "/api/v1/exams/{exam_id}/documents/power",
    "pdf": "/api/v1/exams/{exam_id}/draft/pdf",
}


def test_post_analysis_devuelve_job_done_inmediato(examiner_client: APIClient, exam: Exam) -> None:
    """Con Celery EAGER, POST /analysis -> {jobId} y el job ya está DONE."""
    response = examiner_client.post(ANALYSIS_URL.format(exam_id=exam.pk))
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"jobId"}

    job = examiner_client.get(JOB_URL.format(job_id=body["jobId"]))
    assert job.status_code == 200
    job_body = job.json()
    assert job_body["status"] == "DONE"
    assert job_body["progress"] == 100
    assert job_body["error"] is None
    # Resultado del job con claves camelCase exactas del contrato:
    assert set(job_body["result"]) == {"examId", "aiConfidence"}
    assert job_body["result"]["examId"] == str(exam.pk)
    exam.refresh_from_db()
    assert job_body["result"]["aiConfidence"] == exam.ai_confidence


def test_analysis_completa_exam(examiner_client: APIClient, exam: Exam) -> None:
    """Tras el análisis: exam AI_COMPLETED con aiConfidence y requiresHumanReview False."""
    examiner_client.post(ANALYSIS_URL.format(exam_id=exam.pk))
    exam.refresh_from_db()
    assert exam.status == "AI_COMPLETED"
    assert exam.ai_confidence is not None
    assert exam.last_analysis_at is not None
    assert exam.requires_human_review is False  # 'SOL CARIBE' confía >70


def test_confidence_baja_marca_revision_humana(
    examiner_client: APIClient, low_confidence_exam: Exam
) -> None:
    """Regla 1: confianza <70 => requiresHumanReview=True."""
    response = examiner_client.post(ANALYSIS_URL.format(exam_id=low_confidence_exam.pk))
    assert response.status_code == 200
    low_confidence_exam.refresh_from_db()
    assert low_confidence_exam.ai_confidence is not None
    assert low_confidence_exam.ai_confidence < 70
    assert low_confidence_exam.requires_human_review is True


def test_analisis_es_idempotente(examiner_client: APIClient, exam: Exam) -> None:
    """Re-ejecutar el análisis sobrescribe resultados sin romper nada."""
    first = examiner_client.post(ANALYSIS_URL.format(exam_id=exam.pk)).json()
    second = examiner_client.post(ANALYSIS_URL.format(exam_id=exam.pk)).json()
    assert first["jobId"] != second["jobId"]
    job = examiner_client.get(JOB_URL.format(job_id=second["jobId"]))
    assert job.json()["status"] == "DONE"
    exam.refresh_from_db()
    assert exam.status == "AI_COMPLETED"


def test_tabs_404_antes_del_analisis(examiner_client: APIClient, exam: Exam) -> None:
    """Sin análisis: niza/distinctiveness/power/pdf -> 404 NOT_FOUND; interferencias []."""
    for tab in ("niza", "distinctiveness", "power", "pdf"):
        response = examiner_client.get(TABS[tab].format(exam_id=exam.pk))
        assert response.status_code == 404, tab
        assert response.json()["code"] == "NOT_FOUND"

    interferences = examiner_client.get(TABS["interferences"].format(exam_id=exam.pk))
    assert interferences.status_code == 200
    assert interferences.json() == []


def test_power_404_formato_contrato(examiner_client: APIClient, exam: Exam) -> None:
    """GET /documents/power sin análisis -> 404 {code: NOT_FOUND, message}."""
    response = examiner_client.get(TABS["power"].format(exam_id=exam.pk))
    assert response.status_code == 404
    body = response.json()
    assert set(body) >= {"code", "message"}
    assert body["code"] == "NOT_FOUND"


def test_tabs_disponibles_tras_analisis(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """Tras el análisis las 3 validaciones existen con claves camelCase del contrato."""
    exam_id = analyzed_exam.pk

    interferences = examiner_client.get(TABS["interferences"].format(exam_id=exam_id)).json()
    assert isinstance(interferences, list)
    assert len(interferences) >= 1
    first = interferences[0]
    assert set(first) == {
        "id",
        "trademarkName",
        "holder",
        "nizaClass",
        "similarityTypes",
        "score",
        "explanation",
        "source",
        "registrationNumber",
        "visualSimilarityUrl",
    }
    scores = [item["score"] for item in interferences]
    assert scores == sorted(scores, reverse=True)

    niza = examiner_client.get(TABS["niza"].format(exam_id=exam_id)).json()
    assert set(niza) == {"items", "overallConfidence", "allValid", "summary"}
    assert niza["items"][0]["currentClass"] == 25
    assert set(niza["items"][0]) == {
        "id",
        "term",
        "currentClass",
        "suggestedClass",
        "confidence",
        "isValid",
        "observation",
    }

    distinct = examiner_client.get(TABS["distinctiveness"].format(exam_id=exam_id)).json()
    assert set(distinct) == {
        "level",
        "isGeneric",
        "isDescriptive",
        "isLackingDistinctiveness",
        "confidence",
        "explanation",
        "normativeReference",
        "suggestions",
    }

    power = examiner_client.get(TABS["power"].format(exam_id=exam_id)).json()
    assert set(power) == {
        "documentName",
        "documentUrl",
        "ocrText",
        "fields",
        "issues",
        "boundingBoxes",
        "ocrConfidence",
    }
    assert set(power["fields"]) == {
        "holderName",
        "representativeName",
        "powerNumber",
        "powerDate",
        "validUntil",
    }
    assert power["issues"] == []  # poder válido del fixture `exam`


def test_start_analysis_marca_auditoria(exam: Exam, examiner_user: User) -> None:
    """El servicio start_analysis deja eventos de auditoría (iniciado y completado)."""
    from apps.audit.models import AuditEvent
    from apps.exams.services import start_analysis

    start_analysis(exam, examiner_user, request=None)
    exam.refresh_from_db()
    assert exam.status == "AI_COMPLETED"
    actions = set(
        AuditEvent.objects.filter(resource_id=str(exam.pk)).values_list("action", flat=True)
    )
    assert {"ANALYSIS_STARTED", "ANALYSIS_COMPLETED"} <= actions


def test_run_analysis_directo(exam: Exam) -> None:
    """La tarea directa (sin HTTP) completa el análisis del examen."""
    from apps.audit.models import AuditEvent

    run_analysis(str(exam.pk), create_job("Directo"))
    exam.refresh_from_db()
    assert exam.status == "AI_COMPLETED"
    assert AuditEvent.objects.filter(resource_id=str(exam.pk), action="ANALYSIS_COMPLETED").exists()


def test_run_analysis_fallo_revierte_estado(monkeypatch: pytest.MonkeyPatch, exam: Exam) -> None:
    """Si el motor falla, el job queda FAILED y el examen vuelve a PENDING."""
    from apps.ai_engine.interfaces import SignContext
    from apps.common.jobs import get_job
    from apps.exams.services import build_engine_context

    def boom(ctx: SignContext) -> None:
        raise RuntimeError("motor no disponible")

    class MotorRoto:
        analyze_interferences = staticmethod(boom)

    # Sin reintentos (backoff de Celery): el primer fallo se propaga ya.
    def _retry_sin_espera(
        *args: object, exc: BaseException | None = None, **kwargs: object
    ) -> None:
        assert exc is not None
        raise exc

    monkeypatch.setattr("apps.exams.tasks.get_ai_engine", lambda: MotorRoto())
    monkeypatch.setattr(run_analysis, "retry", _retry_sin_espera)
    job_id = create_job("Fallo")
    with pytest.raises(RuntimeError):
        run_analysis(str(exam.pk), job_id)
    exam.refresh_from_db()
    assert exam.status == "PENDING"
    job_state = get_job(job_id)
    assert job_state is not None
    assert job_state["status"] == "FAILED"
    assert "motor no disponible" in (job_state["error"] or "")
    assert build_engine_context(exam).file_number == exam.file_number
