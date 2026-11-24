"""Pruebas de concurrencia de rollback y re-entrenamiento (hallazgo 2).

- POST /admin/model-versions/{id}/rollback simultáneos: `select_for_update`
  sobre objetivo+activa serializa a los admins; al final existe EXACTAMENTE
  UNA versión ACTIVE (la restricción parcial unique_active_model_version es
  el backstop de BD) y el perdedor obtiene 409 ALREADY_ACTIVE.
- POST /admin/retrain simultáneos: candado SETNX global `retrain` ->
  un 200 y un 409 RETRAIN_IN_PROGRESS; un solo RetrainJob.
"""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_ops.models import RetrainJob
from apps.common.tests.concurrency import make_client, post_concurrent, run_threads
from apps.model_registry.models import ModelVersion, VersionStatus

pytestmark = pytest.mark.django_db(transaction=True)

RETRAIN_URL = "/api/v1/admin/retrain"


def _rollback_url(version_id) -> str:  # type: ignore[no-untyped-def]
    return f"/api/v1/admin/model-versions/{version_id}/rollback"


def test_concurrent_rollback(admin_user: User, second_admin_user: User) -> None:
    """Dos admins hacen rollback a la MISMA versión archivada a la vez.

    Invariante del hallazgo: sin estado inconsistente — exactamente una ACTIVE
    (la versión objetivo), códigos del contrato (200/409, nunca 500 residual).
    En PostgreSQL el perdedor siempre recibe 409 ALREADY_ACTIVE; en SQLite el
    perdedor puede terminar en 200 idempotente (re-activación de la misma
    versión) tras el lock transitorio; el estado final es idéntico.
    """
    ModelVersion.objects.create(
        version="v1.2.0", status=VersionStatus.ARCHIVED, metrics={"f1": 0.80}
    )
    ModelVersion.objects.create(version="v1.3.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.82})
    objetivo = ModelVersion.objects.get(version="v1.2.0")

    outcomes: list[tuple[int, dict]] = []

    def rollback(user: User) -> None:
        client = make_client(user)
        response = post_concurrent(client, _rollback_url(objetivo.pk), {})
        outcomes.append((response.status_code, response.json()))

    run_threads([lambda: rollback(admin_user), lambda: rollback(second_admin_user)])

    codes = [code for code, _ in outcomes]
    assert set(codes) <= {200, 409}, f"Outcomes fuera del contrato: {outcomes}"
    assert codes.count(200) >= 1
    for code, body in outcomes:
        if code == 409:
            assert body["code"] == "CONFLICT"
            assert body["details"]["reason"] == "ALREADY_ACTIVE"

    # Estado final consistente: una única ACTIVE y es la versión objetivo.
    activas = ModelVersion.objects.filter(status=VersionStatus.ACTIVE)
    assert activas.count() == 1
    assert activas.get().pk == objetivo.pk


def test_rollback_secuencial_repetido_409(admin_client: APIClient) -> None:
    """Rollback a la versión ya activa -> 409 ALREADY_ACTIVE (determinista)."""
    ModelVersion.objects.create(
        version="v1.0.0", status=VersionStatus.ARCHIVED, metrics={"f1": 0.80}
    )
    ModelVersion.objects.create(version="v1.1.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.81})
    objetivo = ModelVersion.objects.get(version="v1.0.0")

    first = admin_client.post(_rollback_url(objetivo.pk), {}, format="json")
    assert first.status_code == 200
    second = admin_client.post(_rollback_url(objetivo.pk), {}, format="json")
    assert second.status_code == 409
    assert second.json()["details"]["reason"] == "ALREADY_ACTIVE"


def test_concurrent_retrain(admin_user: User, second_admin_user: User) -> None:
    """Doble trigger simultáneo -> un 200 con jobId y un 409 RETRAIN_IN_PROGRESS."""
    ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.85})

    outcomes: list[tuple[int, dict]] = []

    def disparar(user: User) -> None:
        client = make_client(user)
        response = post_concurrent(client, RETRAIN_URL, {"reason": "prueba"})
        outcomes.append((response.status_code, response.json()))

    run_threads([lambda: disparar(admin_user), lambda: disparar(second_admin_user)])

    codes = sorted(code for code, _ in outcomes)
    assert codes == [200, 409], f"Outcomes inesperados: {outcomes}"
    loser = outcomes[[code for code, _ in outcomes].index(409)][1]
    assert loser["code"] == "CONFLICT"
    assert loser["details"]["reason"] == "RETRAIN_IN_PROGRESS"
    assert RetrainJob.objects.count() == 1
    # El ganador ejecutó (eager) y liberó el candado: un único ACTIVE en BD.
    assert ModelVersion.objects.filter(status=VersionStatus.ACTIVE).count() == 1


def test_retrain_secuencial_tras_completar(admin_client: APIClient) -> None:
    """Tras un re-entrenamiento SUCCESS el candado se libera: un nuevo disparo pasa."""
    ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.85})

    first = admin_client.post(RETRAIN_URL, {"reason": "primero"}, format="json")
    assert first.status_code == 200
    second = admin_client.post(RETRAIN_URL, {"reason": "segundo"}, format="json")
    assert second.status_code == 200
    assert RetrainJob.objects.count() == 2
