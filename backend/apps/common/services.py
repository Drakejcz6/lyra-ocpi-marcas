"""Servicios transversales de salud: health checks profundos (hallazgo P2.10).

La lógica vive aquí (principio Service Layer); las vistas solo deciden el
código HTTP (200/503) y serializan. Cada check devuelve un `ComponentHealth`
inmutable con nombre, estado, latencia (ms) y detalle del fallo — el detalle
que la operación de la intranet necesita para diagnosticar SIN entrar al
contenedor (¿es Redis? ¿la BD? ¿el worker?).

Estados: `ok` (el componente responde) y `down` (no responde o no está
configurado). `full` agrega: 200 solo si TODOS son ok.

Notas de diseño:
- BD: `SELECT 1` por la conexión por defecto (idéntico pool que usa la app).
- Redis: cliente efímero con socket timeout 2 s contra `REDIS_URL` (broker de
  Celery, cache de jobs/dashboard y almacén de idempotencia — un Redis caído
  degrada idempotencia/candados, ver DEPLOYMENT §4.1).
- Celery: `control.inspect().ping()` con timeout 2 s. Con
  `CELERY_TASK_ALWAYS_EAGER` (desarrollo sin worker) no aplica la inspección:
  se reporta `ok` con detalle "modo EAGER" para no alarmar en entornos sin
  despliegue de workers.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import connection, models
from redis import Redis as RedisClient
from redis.exceptions import RedisError

logger = logging.getLogger("ocpi.health")


class HealthStatus(models.TextChoices):
    """Estados de los componentes de salud (hallazgo P2.10).

    TextChoices compartido (y registrado en ENUM_NAME_OVERRIDES como
    `HealthStatusEnum`) para que el schema genere UN enum en lugar de dos
    enums anónimos con colisión de nombres (warning de spectacular).
    """

    OK = "ok", "Operativo"
    DOWN = "down", "Caído o sin configurar"


STATUS_OK = HealthStatus.OK.value
STATUS_DOWN = HealthStatus.DOWN.value

_PING_TIMEOUT_SECONDS = 2.0
_DETAIL_MAX_CHARS = 200


@dataclass(frozen=True)
class ComponentHealth:
    """Resultado de la verificación de UN componente (db/redis/celery)."""

    name: str
    status: str  # STATUS_OK | STATUS_DOWN
    latency_ms: float | None = None
    detail: str = ""

    def to_payload(self) -> dict[str, Any]:
        """Payload de respuesta (claves snake_case; el renderer cameliza)."""
        return {
            "name": self.name,
            "status": self.status,
            "latency_ms": self.latency_ms,
            "detail": self.detail,
        }


def _detail(exc: Exception) -> str:
    """Mensaje acotado del fallo (sin stacktrace ni secretos de conexión)."""
    return str(exc)[:_DETAIL_MAX_CHARS] or exc.__class__.__name__


def check_database() -> ComponentHealth:
    """`SELECT 1` contra PostgreSQL (200/503 según resultado)."""
    started = time.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de BD = down
        logger.warning("Health check database DOWN: %s", _detail(exc))
        return ComponentHealth("database", STATUS_DOWN, detail=_detail(exc))
    latency_ms = (time.perf_counter() - started) * 1000
    return ComponentHealth("database", STATUS_OK, latency_ms=round(latency_ms, 2))


def check_redis() -> ComponentHealth:
    """`PING` contra Redis (broker/cache/idempotencia); 200/503."""
    redis_url = getattr(settings, "REDIS_URL", "")
    if not redis_url:
        return ComponentHealth(
            "redis",
            STATUS_DOWN,
            detail="REDIS_URL no configurada (cache LocMem y broker en memoria).",
        )
    started = time.perf_counter()
    try:
        client = RedisClient.from_url(
            redis_url,
            socket_connect_timeout=_PING_TIMEOUT_SECONDS,
            socket_timeout=_PING_TIMEOUT_SECONDS,
        )
        if not client.ping():
            return ComponentHealth("redis", STATUS_DOWN, detail="PING sin respuesta PONG")
    except (RedisError, OSError, ValueError) as exc:
        logger.warning("Health check redis DOWN: %s", _detail(exc))
        return ComponentHealth("redis", STATUS_DOWN, detail=_detail(exc))
    latency_ms = (time.perf_counter() - started) * 1000
    return ComponentHealth("redis", STATUS_OK, latency_ms=round(latency_ms, 2))


def check_celery() -> ComponentHealth:
    """`inspect().ping()` de workers Celery (timeout 2 s); 200/503.

    En modo EAGER (tareas inline, desarrollo/pruebas) la inspección de workers
    no aplica: se reporta `ok` con el detalle correspondiente.
    """
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        return ComponentHealth(
            "celery",
            STATUS_OK,
            detail="modo EAGER (tareas inline): la inspección de workers no aplica.",
        )
    started = time.perf_counter()
    try:
        # Import perezoso: construir la app Celery no debe ser un coste de
        # import de este módulo (los tests de schema no la necesitan).
        from config.celery import app as celery_app

        inspector = celery_app.control.inspect(timeout=_PING_TIMEOUT_SECONDS)
        pings = inspector.ping()
    except Exception as exc:  # noqa: BLE001 - broker caído u error de transporte
        logger.warning("Health check celery DOWN: %s", _detail(exc))
        return ComponentHealth("celery", STATUS_DOWN, detail=_detail(exc))
    latency_ms = (time.perf_counter() - started) * 1000
    if not pings:
        return ComponentHealth(
            "celery",
            STATUS_DOWN,
            latency_ms=round(latency_ms, 2),
            detail=f"ningún worker respondió a ping en {_PING_TIMEOUT_SECONDS:.0f} s.",
        )
    workers = ", ".join(sorted(str(name) for name in pings))
    return ComponentHealth(
        "celery",
        STATUS_OK,
        latency_ms=round(latency_ms, 2),
        detail=f"workers: {workers}",
    )


def full_health() -> tuple[str, tuple[ComponentHealth, ...]]:
    """Agrega los 3 checks: `ok` solo si TODOS los componentes responden."""
    components = (check_database(), check_redis(), check_celery())
    status = STATUS_OK if all(c.status == STATUS_OK for c in components) else STATUS_DOWN
    return status, components
