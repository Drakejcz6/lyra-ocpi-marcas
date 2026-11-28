"""Pruebas de throttling de operaciones ADMIN (hallazgo P2.1).

Scopes: retrain 2/h, rollback 5/h. Ambos endpoints ya se serializan con
candados (SETNX global / select_for_update); el throttle añade la cuota HTTP
por cliente. Como el throttle corre en dispatch (antes del handler), las
respuestas 409 de negocio TAMBIÉN consumen cuota.
"""

import pytest
from rest_framework.test import APIClient

from apps.common.tests.throttle_helpers import rates
from apps.model_registry.models import ModelVersion, VersionStatus

pytestmark = pytest.mark.django_db

RETRAIN_URL = "/api/v1/admin/retrain"


def _rollback_url(version_id: str) -> str:
    return f"/api/v1/admin/model-versions/{version_id}/rollback"


def test_retrain_admin_throttled(admin_client: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """r1 -> 200 (job creado); r2 -> 409 (candado); r3 -> 429 (cuota agotada).

    Con la tarea Celery simulada (sin .delay), el RetrainJob queda PENDING y
    el candado global `retrain` tomado: el segundo POST choca con el conflicto
    de negocio (consumiendo cuota) y el tercero la encuentra agotada.
    """
    monkeypatch.setattr("apps.admin_ops.tasks.retrain_model.delay", lambda *a, **k: None)

    with rates(retrain="2/hour"):
        r1 = admin_client.post(RETRAIN_URL, {}, format="json")
        r2 = admin_client.post(RETRAIN_URL, {}, format="json")
        r3 = admin_client.post(RETRAIN_URL, {}, format="json")

    assert r1.status_code == 200
    assert r1.json()["jobId"]
    assert r2.status_code == 409
    assert r2.json()["details"]["reason"] == "RETRAIN_IN_PROGRESS"
    assert r3.status_code == 429


def test_retrain_throttled_no_crea_job(
    admin_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El 429 no crea RetrainJob (el throttle corre antes del handler)."""
    from apps.admin_ops.models import RetrainJob

    monkeypatch.setattr("apps.admin_ops.tasks.retrain_model.delay", lambda *a, **k: None)

    with rates(retrain="1/hour"):
        admin_client.post(RETRAIN_URL, {}, format="json")
        assert RetrainJob.objects.count() == 1

        rechazado = admin_client.post(RETRAIN_URL, {}, format="json")
    assert rechazado.status_code == 429
    assert RetrainJob.objects.count() == 1


def test_retrain_examiner_403_antes_de_consumir_cuota(examiner_client: APIClient) -> None:
    """El 403 de permisos no consume la cuota scoped (permisos > throttle).

    En el dispatch de DRF check_permissions corre ANTES de check_throttles:
    un rol insuficiente jamás debe descontar cuota (ni abuso ni error del
    frontend la gastan).
    """
    with rates(retrain="1/hour"):
        r1 = examiner_client.post(RETRAIN_URL, {}, format="json")
        r2 = examiner_client.post(RETRAIN_URL, {}, format="json")
    assert r1.status_code == 403
    assert r2.status_code == 403


def test_rollback_admin_throttled(admin_client: APIClient) -> None:
    """3 rollbacks con límite 2/hour: 200, 200, 429 (sin F1 degradation).

    Cada rollback activa una versión SHADOW distinta con métricas idénticas
    (la guardia de F1 no dispara): los dos primeros consumen la cuota y el
    tercero recibe 429 antes de tocar el servicio.
    """
    activa = ModelVersion.objects.create(
        version="v1.0.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.80}
    )
    v2 = ModelVersion.objects.create(version="v1.1.0", metrics={"f1": 0.80})
    v3 = ModelVersion.objects.create(version="v1.2.0", metrics={"f1": 0.80})
    v4 = ModelVersion.objects.create(version="v1.3.0", metrics={"f1": 0.80})
    assert activa.status == VersionStatus.ACTIVE

    with rates(rollback="2/hour"):
        r1 = admin_client.post(_rollback_url(str(v2.pk)), {}, format="json")
        r2 = admin_client.post(_rollback_url(str(v3.pk)), {}, format="json")
        r3 = admin_client.post(_rollback_url(str(v4.pk)), {}, format="json")

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
