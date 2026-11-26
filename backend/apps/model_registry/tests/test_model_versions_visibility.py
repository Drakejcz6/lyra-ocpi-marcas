"""Pruebas de visibilidad del ciclo de vida del modelo (hallazgo P2.7).

- El estado SHADOW es visible para el panel ADMIN/SUPERVISOR con sus métricas
  y el enum exacto ACTIVE|SHADOW|ARCHIVED (ChoiceField -> ModelVersionStatusEnum).
- GET /admin/model-versions devuelve las versiones ordenadas ACTIVE primero,
  luego SHADOW y al final ARCHIVED (por fecha desc dentro de cada grupo),
  orden que el frontend consume tal cual.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.model_registry.models import ModelVersion, VersionStatus

pytestmark = pytest.mark.django_db

VERSIONS_URL = "/api/v1/admin/model-versions"


def _version(
    version: str, status: str, *, minutes_ago: int, metrics: dict | None = None
) -> ModelVersion:
    """ModelVersion con `trained_at` controlado (auto_now_add se retrodatea)."""
    instance = ModelVersion.objects.create(
        version=version, status=status, metrics=metrics or {"f1": 0.8}
    )
    ModelVersion.objects.filter(pk=instance.pk).update(
        trained_at=timezone.now() - timedelta(minutes=minutes_ago)
    )
    return instance


def test_model_versions_returns_shadow(admin_client: APIClient) -> None:
    """La versión SHADOW (candidata a despliegue) es visible con sus métricas.

    El serializer expone `status` restringido al ciclo de vida del contrato y
    las `metrics` completas (precision/recall/f1/accuracy): el operador puede
    comparar la candidata SHADOW contra la ACTIVE antes de activarla.
    """
    _version("v1.0.0", VersionStatus.ACTIVE, minutes_ago=60, metrics={"f1": 0.82})
    shadow = _version(
        "v1.1.0",
        VersionStatus.SHADOW,
        minutes_ago=10,
        metrics={"precision": 0.91, "recall": 0.88, "f1": 0.89, "accuracy": 0.90},
    )

    response = admin_client.get(VERSIONS_URL)
    assert response.status_code == 200
    body = response.json()
    shadow_item = next(item for item in body if item["version"] == "v1.1.0")
    assert shadow_item["id"] == str(shadow.pk)
    assert shadow_item["status"] == "SHADOW"
    assert shadow_item["metrics"]["f1"] == 0.89
    assert set(item["status"] for item in body) <= {"ACTIVE", "SHADOW", "ARCHIVED"}


def test_model_versions_ordering(admin_client: APIClient) -> None:
    """Orden ACTIVE -> SHADOW -> ARCHIVED, fecha desc dentro de cada grupo."""
    _version("v0.9.0", VersionStatus.ARCHIVED, minutes_ago=300)
    _version("v1.0.0", VersionStatus.ACTIVE, minutes_ago=120)
    _version("v1.2.0", VersionStatus.SHADOW, minutes_ago=15)
    _version("v1.1.0", VersionStatus.SHADOW, minutes_ago=60)

    response = admin_client.get(VERSIONS_URL)
    assert response.status_code == 200
    orden = [item["version"] for item in response.json()]
    assert orden == ["v1.0.0", "v1.2.0", "v1.1.0", "v0.9.0"]
    estados = [item["status"] for item in response.json()]
    assert estados == ["ACTIVE", "SHADOW", "SHADOW", "ARCHIVED"]


def test_model_versions_orden_en_selector_sin_api(admin_client: APIClient) -> None:
    """El selector `list_versions` aplica el mismo orden (fuente única)."""
    from apps.model_registry.selectors import list_versions

    _version("v0.8.0", VersionStatus.ARCHIVED, minutes_ago=400)
    activa = _version("v1.0.0", VersionStatus.ACTIVE, minutes_ago=120)
    _version("v1.1.0", VersionStatus.SHADOW, minutes_ago=30)

    primeras = list(list_versions().values_list("version", flat=True))
    assert primeras[0] == activa.version
    assert primeras == ["v1.0.0", "v1.1.0", "v0.8.0"]
