"""Pruebas de colisión de semver en re-entrenamiento (contract testing).

schemathesis detectó un 500 real (`UNIQUE constraint failed:
model_registry_modelversion.version`): si un despliegue previo fue abortado
por la guardia de F1, la versión propuesta queda SHADOW y la activa no avanza;
el siguiente re-entrenamiento recalculaba el MISMO semver y la creación
moría con IntegrityError. La corrección (`_next_free_version_string`)
incrementa el patch hasta el primer semver libre.
"""

import pytest

from apps.admin_ops.models import RetrainJob, RetrainStatus
from apps.admin_ops.tasks import retrain_model
from apps.model_registry.models import ModelVersion, VersionStatus

pytestmark = pytest.mark.django_db


def test_retrain_after_aborted_shadow_version_does_not_collide() -> None:
    """Con v1.4.3 SHADOW (abortada) y v1.4.2 activa, el retrain crea v1.4.4."""
    ModelVersion.objects.create(version="v1.4.2", status=VersionStatus.ACTIVE, metrics={"f1": 0.80})
    # Despliegue previo abortado por la guardia de F1: propuesta SHADOW, la
    # activa sigue siendo v1.4.2 -> el siguiente retrain recalculaba v1.4.3.
    ModelVersion.objects.create(version="v1.4.3", status=VersionStatus.SHADOW)

    job = RetrainJob.objects.create(trigger="MANUAL", reason="colisión semver")
    # No debe lanzar IntegrityError (antes: UNIQUE constraint failed -> 500).
    retrain_model(str(job.pk), "MANUAL", None)

    job.refresh_from_db()
    assert job.status in (RetrainStatus.SUCCESS, RetrainStatus.FAILED)
    assert ModelVersion.objects.filter(version="v1.4.4").exists()


def test_next_free_version_string_bumps_until_free() -> None:
    """El helper incrementa el patch hasta el primer semver no existente."""
    from apps.admin_ops.tasks import _next_free_version_string

    ModelVersion.objects.create(version="v1.4.3", status=VersionStatus.SHADOW)
    ModelVersion.objects.create(version="v1.4.4", status=VersionStatus.SHADOW)
    # activa v1.4.2 con v1.4.3 y v1.4.4 ocupadas -> v1.4.5
    assert _next_free_version_string("v1.4.2") == "v1.4.5"
    # sin versión activa y v1.0.0 existente -> v1.0.1
    ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.SHADOW)
    assert _next_free_version_string(None) == "v1.0.1"
    # sin nada ocupado -> el sucesor directo
    assert _next_free_version_string("v2.0.0") == "v2.0.1"
