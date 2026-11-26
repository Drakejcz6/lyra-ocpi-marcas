"""Pruebas de admin_ops y model_registry: retrain, rollback, monitoring y permisos."""

import uuid

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_ops.models import RetrainJob, RetrainStatus
from apps.audit.models import AuditEvent
from apps.exams.models import Exam
from apps.model_registry.models import ModelVersion, VersionStatus
from apps.model_registry.services import activate_version

pytestmark = pytest.mark.django_db

RETRAIN_URL = "/api/v1/admin/retrain"
MONITORING_URL = "/api/v1/admin/monitoring"
VERSIONS_URL = "/api/v1/admin/model-versions"


def _rollback_url(version_id: uuid.UUID) -> str:
    return f"{VERSIONS_URL}/{version_id}/rollback"


def test_retrain_admin_crea_version_activa(admin_client: APIClient) -> None:
    """POST /admin/retrain (ADMIN) -> {jobId}; nueva versión ACTIVE y anterior ARCHIVED."""
    antigua = ModelVersion.objects.create(
        version="v1.4.2",
        status=VersionStatus.ACTIVE,
        metrics={"precision": 0.86, "recall": 0.84, "f1": 0.85, "accuracy": 0.88},
    )
    response = admin_client.post(RETRAIN_URL, {"reason": "prueba"}, format="json")
    assert response.status_code == 200
    job_id = response.json()["jobId"]

    job = RetrainJob.objects.get(pk=job_id)
    assert job.status == "SUCCESS"
    nueva = job.model_version
    assert nueva is not None and nueva.version == "v1.4.3"
    nueva.refresh_from_db()
    antigua.refresh_from_db()
    assert nueva.status == VersionStatus.ACTIVE
    assert antigua.status == VersionStatus.ARCHIVED
    assert ModelVersion.objects.filter(status=VersionStatus.ACTIVE).count() == 1
    assert AuditEvent.objects.filter(action="MODEL_RETRAINED").exists()


def test_retrain_sin_reason_ok(admin_client: APIClient) -> None:
    """POST /admin/retrain sin body -> 200 {jobId} (reason opcional)."""
    response = admin_client.post(RETRAIN_URL, {}, format="json")
    assert response.status_code == 200
    assert "jobId" in response.json()


@pytest.mark.parametrize("client_fixture", ["examiner_client", "supervisor_client"])
def test_retrain_403_para_no_admin(client_fixture: str, request: pytest.FixtureRequest) -> None:
    """403 {code: FORBIDDEN} para EXAMINER y SUPERVISOR."""
    client: APIClient = request.getfixturevalue(client_fixture)
    response = client.post(RETRAIN_URL, {}, format="json")
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_retrain_rechazado_si_ya_hay_running(admin_client: APIClient) -> None:
    """Nunca deben coexistir dos re-entrenamientos (409 RETRAIN_IN_PROGRESS)."""
    RetrainJob.objects.create(trigger="AUTO_100", status="RUNNING")
    response = admin_client.post(RETRAIN_URL, {}, format="json")
    assert response.status_code == 409
    assert response.json()["details"]["reason"] == "RETRAIN_IN_PROGRESS"


def test_monitoring_estructura_camel_case(admin_client: APIClient) -> None:
    """GET /admin/monitoring -> MonitoringMetrics completo con claves camelCase."""
    from apps.exams.tests.factories import ExamFactory

    ExamFactory(status="AI_COMPLETED", ai_confidence=65.0, products=[("P", 25)])
    response = admin_client.get(MONITORING_URL)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "byVersion",
        "acceptanceRate",
        "lowConfidenceCases",
        "avgProcessingTimeDays",
        "interferencesPerExam",
        "drift",
        "generatedAt",
    }
    assert isinstance(body["byVersion"], list)
    assert body["lowConfidenceCases"] == 1
    assert body["drift"] and set(body["drift"][0]) == {
        "metric",
        "value",
        "threshold",
        "unit",
        "flagged",
    }
    assert {item["metric"] for item in body["drift"]} == {
        "acceptance_rate",
        "low_confidence_rate",
        "interferences_per_exam",
    }


def test_monitoring_403_examiner(examiner_client: APIClient) -> None:
    response = examiner_client.get(MONITORING_URL)
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_model_versions_lista_supervisor(supervisor_client: APIClient) -> None:
    """GET /admin/model-versions (SUPERVISOR ok) -> ModelVersion[] sin paginar."""
    ModelVersion.objects.create(
        version="v1.0.0", status=VersionStatus.ARCHIVED, metrics={"f1": 0.7}
    )
    ModelVersion.objects.create(version="v1.1.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.8})
    response = supervisor_client.get(VERSIONS_URL)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list) and len(body) == 2
    assert all(
        set(item) == {"id", "version", "trainedAt", "trainedBy", "status", "metrics", "notes"}
        for item in body
    )
    assert body[0]["version"] == "v1.1.0"  # orden -trainedAt
    assert body[0]["trainedBy"] == "sistema"


def test_model_versions_403_examiner(examiner_client: APIClient) -> None:
    assert examiner_client.get(VERSIONS_URL).status_code == 403


def test_rollback_a_version_mas_antigua(admin_client: APIClient) -> None:
    """Rollback a versión previa siempre permitido -> versión ACTIVE de nuevo."""
    antigua = ModelVersion.objects.create(
        version="v1.2.0", status=VersionStatus.ARCHIVED, metrics={"f1": 0.80}
    )
    activa = ModelVersion.objects.create(
        version="v1.3.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.82}
    )
    response = admin_client.post(_rollback_url(antigua.pk), {}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "v1.2.0"
    assert body["status"] == "ACTIVE"
    activa.refresh_from_db()
    antigua.refresh_from_db()
    assert activa.status == VersionStatus.ARCHIVED
    assert antigua.status == VersionStatus.ACTIVE
    assert AuditEvent.objects.filter(action="MODEL_ROLLBACK").exists()


def test_rollback_409_f1_degradation(admin_client: APIClient) -> None:
    """Regla 4: rollback a versión MÁS NUEVA con F1 degradado >5% -> 409."""
    activa = ModelVersion.objects.create(
        version="v1.3.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.80}
    )
    degradada = ModelVersion.objects.create(
        version="v1.3.1", status=VersionStatus.SHADOW, metrics={"f1": 0.60}  # 0.60 < 0.80*0.95
    )
    response = admin_client.post(_rollback_url(degradada.pk), {}, format="json")
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CONFLICT"
    assert body["details"]["reason"] == "F1_DEGRADATION"
    activa.refresh_from_db()
    degradada.refresh_from_db()
    assert activa.status == VersionStatus.ACTIVE
    assert degradada.status == VersionStatus.SHADOW


def test_rollback_409_ya_activa(admin_client: APIClient) -> None:
    activa = ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.ACTIVE)
    response = admin_client.post(_rollback_url(activa.pk), {}, format="json")
    assert response.status_code == 409
    assert response.json()["details"]["reason"] == "ALREADY_ACTIVE"


def test_rollback_404(admin_client: APIClient) -> None:
    response = admin_client.post(_rollback_url(uuid.uuid4()), {}, format="json")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_activate_version_unico_active(admin_client: APIClient) -> None:
    """La restricción parcial garantiza una única ACTIVE (regla de negocio)."""
    v1 = ModelVersion.objects.create(
        version="v1.0.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.8}
    )
    v2 = ModelVersion.objects.create(
        version="v1.0.1", status=VersionStatus.SHADOW, metrics={"f1": 0.9}
    )
    activate_version(v2, demote_note="prueba")
    v1.refresh_from_db()
    assert v1.status == VersionStatus.ARCHIVED
    assert v1.rollback_reason == "prueba"
    assert ModelVersion.objects.filter(status=VersionStatus.ACTIVE).count() == 1


def test_retrain_con_feedback_consumido(admin_client: APIClient, analyzed_exam: Exam) -> None:
    """El re-entrenamiento marca el feedback pendiente como usado (regla 3)."""
    from apps.feedback.models import Feedback

    Feedback.objects.create(
        exam=analyzed_exam,
        decision_type="accept",
        ai_output_snapshot={},
        human_decision_snapshot={},
    )
    admin_client.post(RETRAIN_URL, {}, format="json")
    assert Feedback.objects.filter(used_in_training=False).count() == 0


def test_retrain_abortado_por_f1_degradacion(
    admin_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regla 4 dentro de la tarea: F1 nuevo <95% del activo -> job ABORTED.

    Se parchea random.Random del módulo de la tarea para forzar una fuerte
    degradación determinista (-0.10 de F1) sin depender del azar.
    """
    from apps.admin_ops import tasks as admin_tasks
    from apps.admin_ops.services import create_retrain_job

    ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.90})

    class RngDegradado:
        """RNG controlado: siempre devuelve el mínimo permitido."""

        def __init__(self, seed: str) -> None:
            pass

        def uniform(self, a: float, b: float) -> float:
            return -0.10

    monkeypatch.setattr(admin_tasks.random, "Random", RngDegradado)
    job, lock_token = create_retrain_job("MANUAL", "prueba degradación")
    admin_tasks.retrain_model(str(job.pk), "MANUAL", lock_token)

    job.refresh_from_db()
    assert job.status == RetrainStatus.ABORTED
    assert "F1 degradado" in job.error_message
    # La versión SHADOW nace pero NO se activa (sigue una sola ACTIVE).
    assert ModelVersion.objects.filter(status=VersionStatus.ACTIVE).count() == 1
    assert ModelVersion.objects.filter(status=VersionStatus.SHADOW).count() == 1


def test_selectores_admin_ops() -> None:
    """list_retrain_jobs/get_running_retrain_job funcionan como consultas."""
    from apps.admin_ops.selectors import get_running_retrain_job, list_retrain_jobs

    RetrainJob.objects.create(trigger="AUTO_100", status="RUNNING")
    RetrainJob.objects.create(trigger="MANUAL", status="SUCCESS")
    running = get_running_retrain_job()
    assert running is not None
    assert running.trigger == "AUTO_100"
    assert list_retrain_jobs(limit=1).count() == 1


def test_monitoring_con_decisiones(
    admin_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """La tasa de aceptación mensual se calcula con las decisiones reales."""
    from apps.decisions.services import submit_decision

    submit_decision(analyzed_exam, {"decision": "accept"}, examiner_user, request=None)
    body = admin_client.get(MONITORING_URL).json()
    assert body["acceptanceRate"]
    assert body["acceptanceRate"][-1] == {
        "month": body["acceptanceRate"][-1]["month"],
        "rate": 100.0,
    }
    assert body["avgProcessingTimeDays"] >= 0


def test_selectores_model_registry() -> None:
    """list_versions/get_version_by_id del model_registry (solo lectura)."""
    from apps.model_registry.selectors import get_version_by_id, list_versions

    v1 = ModelVersion.objects.create(version="v0.9.0", status=VersionStatus.ARCHIVED)
    v2 = ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.ACTIVE)
    assert list_versions(limit=1).count() == 1
    assert list_versions()[0].pk == v2.pk  # -trained_at
    assert get_version_by_id(str(v1.pk)) == v1
    assert get_version_by_id("no-es-un-uuid") is None
    assert get_version_by_id("00000000-0000-0000-0000-000000000000") is None
