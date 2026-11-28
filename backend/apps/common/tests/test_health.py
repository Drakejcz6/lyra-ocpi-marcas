"""Pruebas de los health checks profundos (hallazgo P2.10).

Endpoints: GET /health (shallow, existente), /health/db, /health/redis,
/health/celery (sondas 200/503 con latencia) y /health/full (agregado,
restringido a ADMIN o X-Internal-Health-Token). Los componentes se simulan
con dobles a nivel primitivo (cursor de BD, cliente Redis, app Celery).
"""

from typing import Any
from unittest.mock import MagicMock

import pytest
from django.db import OperationalError
from django.test import override_settings
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

HEALTH_URL = "/api/v1/health"
HEALTH_DB_URL = "/api/v1/health/db"
HEALTH_REDIS_URL = "/api/v1/health/redis"
HEALTH_CELERY_URL = "/api/v1/health/celery"
HEALTH_FULL_URL = "/api/v1/health/full"
TOKEN_HEADER = "X-Internal-Health-Token"


# ------------------------------------------------------------- dobles -----


class _ExplodingCursor:
    def __enter__(self) -> "_ExplodingCursor":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def execute(self, sql: str) -> None:
        raise OperationalError("connection refused")


class _ExplodingConnection:
    def cursor(self) -> _ExplodingCursor:
        return _ExplodingCursor()


class _FakeRedisClient:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    def ping(self) -> bool:
        return True


class _FakeRedisFactory:
    @classmethod
    def from_url(cls, *args: Any, **kwargs: Any) -> _FakeRedisClient:
        return _FakeRedisClient()


class _DownRedisClient(_FakeRedisClient):
    def ping(self) -> bool:
        raise RedisConnectionError("redis connection refused")


class _DownRedisFactory:
    @classmethod
    def from_url(cls, *args: Any, **kwargs: Any) -> _DownRedisClient:
        return _DownRedisClient()


def _patch_redis_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("apps.common.services.RedisClient", _FakeRedisFactory)


def _patch_redis_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("apps.common.services.RedisClient", _DownRedisFactory)


def _patch_db_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("apps.common.services.connection", _ExplodingConnection())


def _patch_celery(monkeypatch: pytest.MonkeyPatch, *, pong: bool) -> None:
    fake_app = MagicMock()
    fake_app.control.inspect.return_value.ping.return_value = (
        {"celery@worker1": {"ok": "pong"}} if pong else None
    )
    monkeypatch.setattr("config.celery.app", fake_app)


# ------------------------------------------------------- shallow /health --


def test_health_shallow_siempre_200(api_client: APIClient) -> None:
    """GET /health sigue siendo la sonda shallow (proceso vivo => 200)."""
    response = api_client.get(HEALTH_URL)
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ------------------------------------------------------------- /health/db --


def test_health_db_ok(api_client: APIClient) -> None:
    """SELECT 1 contra la BD de pruebas -> 200 con latencia en ms."""
    response = api_client.get(HEALTH_DB_URL)
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "database"
    assert body["status"] == "ok"
    assert body["latencyMs"] is not None and body["latencyMs"] >= 0


def test_health_db_down(api_client: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """BD inalcanzable -> 503 con detalle del fallo (sin stacktrace)."""
    _patch_db_down(monkeypatch)
    response = api_client.get(HEALTH_DB_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "down"
    assert body["name"] == "database"
    assert "connection refused" in body["detail"]


# ---------------------------------------------------------- /health/redis --


def test_health_redis_ok(api_client: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """PING con PONG -> 200 (REDIS_URL simulada vía doble del cliente)."""
    _patch_redis_ok(monkeypatch)
    with override_settings(REDIS_URL="redis://localhost:6399/0"):
        response = api_client.get(HEALTH_REDIS_URL)
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "redis"
    assert body["status"] == "ok"
    assert body["latencyMs"] is not None


def test_health_redis_down(api_client: APIClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Redis inalcanzable -> 503 con el motivo."""
    _patch_redis_down(monkeypatch)
    with override_settings(REDIS_URL="redis://localhost:6399/0"):
        response = api_client.get(HEALTH_REDIS_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "down"
    assert "refused" in body["detail"]


def test_health_redis_no_configurado_down(api_client: APIClient) -> None:
    """Sin REDIS_URL (dev sin Redis) -> 503 declarativo, nunca falso positivo."""
    response = api_client.get(HEALTH_REDIS_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "down"
    assert "REDIS_URL" in body["detail"]


# --------------------------------------------------------- /health/celery --


def test_health_celery_ok_con_workers(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """inspect().ping() con un worker vivo -> 200 y el nombre del worker."""
    _patch_celery(monkeypatch, pong=True)
    with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
        response = api_client.get(HEALTH_CELERY_URL)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "celery@worker1" in body["detail"]


def test_health_celery_down_sin_workers(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin respuesta de workers (timeout 2 s) -> 503."""
    _patch_celery(monkeypatch, pong=False)
    with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
        response = api_client.get(HEALTH_CELERY_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "down"
    assert "worker" in body["detail"]


def test_health_celery_modo_eager_ok(api_client: APIClient) -> None:
    """Con tareas EAGER (dev sin worker) la sonda es ok con detalle explícito."""
    response = api_client.get(HEALTH_CELERY_URL)
    assert response.status_code == 200
    assert "EAGER" in response.json()["detail"]


# ---------------------------------------------------------- /health/full --


def test_health_full_aggregates_ok_para_admin(
    admin_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADMIN autenticado: 200 con los 3 componentes ok (redis simulado)."""
    _patch_redis_ok(monkeypatch)
    with override_settings(REDIS_URL="redis://localhost:6399/0"):
        response = admin_client.get(HEALTH_FULL_URL)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "ocpi-backend"
    assert body["version"]
    assert body["time"]
    assert {c["name"] for c in body["components"]} == {"database", "redis", "celery"}
    assert all(c["status"] == "ok" for c in body["components"])


def test_health_full_aggregates_db_down(
    admin_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BD caída -> 503 con status global down y el detalle por componente."""
    _patch_redis_ok(monkeypatch)
    _patch_db_down(monkeypatch)
    with override_settings(REDIS_URL="redis://localhost:6399/0"):
        response = admin_client.get(HEALTH_FULL_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "down"
    by_name = {c["name"]: c for c in body["components"]}
    assert by_name["database"]["status"] == "down"
    assert "connection refused" in by_name["database"]["detail"]
    assert by_name["redis"]["status"] == "ok"
    assert by_name["celery"]["status"] == "ok"


def test_health_full_redis_no_configurado_degrada(admin_client: APIClient) -> None:
    """Sin REDIS_URL en el entorno de pruebas: el agregado es 503 honesto."""
    response = admin_client.get(HEALTH_FULL_URL)
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "down"
    by_name = {c["name"]: c for c in body["components"]}
    assert by_name["redis"]["status"] == "down"


# --------------------------------------------- autorización de /health/full --


def test_health_full_anonimo_401(api_client: APIClient) -> None:
    response = api_client.get(HEALTH_FULL_URL)
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_health_full_examiner_403(examiner_client: APIClient) -> None:
    response = examiner_client.get(HEALTH_FULL_URL)
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_health_full_supervisor_403(supervisor_client: APIClient) -> None:
    response = supervisor_client.get(HEALTH_FULL_URL)
    assert response.status_code == 403


@override_settings(HEALTH_INTERNAL_TOKEN="secreto-interno-ocpi")
def test_health_full_token_interno_valido_200(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nodo de monitoreo con el token compartido de nginx -> 200 sin JWT."""
    _patch_redis_ok(monkeypatch)
    with override_settings(REDIS_URL="redis://localhost:6399/0"):
        response = api_client.get(HEALTH_FULL_URL, headers={TOKEN_HEADER: "secreto-interno-ocpi"})
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@override_settings(HEALTH_INTERNAL_TOKEN="secreto-interno-ocpi")
def test_health_full_token_interno_invalido_401(api_client: APIClient) -> None:
    response = api_client.get(HEALTH_FULL_URL, headers={TOKEN_HEADER: "otro-token"})
    assert response.status_code == 401
