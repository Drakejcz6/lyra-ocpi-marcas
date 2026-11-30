"""Infraestructura de jobs asíncronos para el polling del frontend.

El frontend consulta GET /api/v1/jobs/{jobId} cada 2 segundos. El estado del
job se guarda en cache (Redis en producción, LocMem en dev) con la forma del
contrato JobStatus:

    {job_id, status: QUEUED|RUNNING|DONE|FAILED, progress, stage?, result?, error?, updatedAt}

Nota: `result` se almacena con claves camelCase ({examId, aiConfidence}) para
respetar el contrato sin transformaciones adicionales.

Lección de incidente (LocMem + worker Celery): el proceso web y el worker
son procesos distintos; LocMemCache NO comparte estado entre ellos, por lo
que el job se creaba en la memoria del web y el worker actualizaba una copia
distinta (o no actualizaba nada porque no la encontraba). El frontend veía
`RUNNING 0%` para siempre. La configuración correcta es Redis en CACHES +
REDIS_URL como broker; `register_job` lo valida al crear el job para que el
error aparezca al iniciar un análisis y no como un bug silencioso.
"""

import logging
import uuid
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

logger = logging.getLogger("ocpi.jobs")

JOB_TTL_SECONDS = 60 * 60 * 24  # 24 h
_MISSING = object()

VALID_STATUSES = ("QUEUED", "RUNNING", "DONE", "FAILED")


def _key(job_id: str) -> str:
    return f"job:{job_id}"


def _validate_backend() -> None:
    """Falla claro si LocMem se usa con worker Celery (bug silencioso).

    LocMemCache no comparte estado entre procesos: el proceso web crea el
    job, el worker Celery lo actualiza en SU propia memoria, y el frontend
    consulta el job original que nunca cambia. El resultado es un polling
    congelado en `RUNNING 0%` sin ningún error visible.

    Aceptamos dos configuraciones válidas:
      1. REDIS_URL configurada -> CACHES=Redis, el estado vive en Redis.
      2. CELERY_TASK_ALWAYS_EAGER=True -> tasks síncronas en el mismo proceso
         web (modo dev sin worker; no hay dos procesos, LocMem es compartido).

    En cualquier otra combinación, se levanta ImproperlyConfigured al crear
    el primer job, no cuando el bug ya está en vuelo.
    """
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        return
    redis_url = getattr(settings, "REDIS_URL", "") or ""
    if redis_url:
        return
    cache_backend = (
        getattr(settings, "CACHES", {}).get("default", {}).get("BACKEND", "")
        if hasattr(settings, "CACHES")
        else ""
    )
    if "locmem" in cache_backend.lower():
        raise ImproperlyConfigured(
            "Los jobs asíncronos requieren REDIS_URL configurada: LocMemCache "
            "no comparte estado entre el proceso web y el worker Celery, y el "
            "frontend vería progreso congelado al 0 % para siempre. "
            "Configure REDIS_URL en .env (ej. redis://localhost:6379/0) o "
            "active CELERY_TASK_ALWAYS_EAGER=True para desarrollo sin worker."
        )


def create_job(stage: str = "En cola") -> str:
    """Crea un job QUEUED con progreso 0 y devuelve su identificador."""
    job_id = uuid.uuid4().hex
    register_job(job_id, stage=stage)
    return job_id


def register_job(job_id: str, *, stage: str = "En cola") -> None:
    """Inicializa el estado de un job con un id ya decidido (p. ej. el PK de una tarea)."""
    _validate_backend()
    cache.set(
        _key(job_id),
        {
            "job_id": str(job_id),
            "status": "QUEUED",
            "progress": 0,
            "stage": stage,
            "result": None,
            "error": None,
            "updatedAt": timezone.now().isoformat(),
        },
        JOB_TTL_SECONDS,
    )


def update_job(
    job_id: str,
    *,
    status: str | None = None,
    progress: int | None = None,
    stage: Any = _MISSING,
    result: Any = _MISSING,
    error: Any = _MISSING,
) -> None:
    """Actualiza parcialmente un job existente (ignora campos no enviados)."""
    current = cache.get(_key(job_id))
    if not current:
        # Diagnóstico: si el job no existe suele ser misconfiguración
        # (LocMem en otro proceso) o TTL expirado. Con Redis + register_job
        # correctos esta rama no debería ejecutarse en flujos legítimos.
        logger.warning(
            "update_job: job %s no existe en caché; se ignora la actualización "
            "(posible LocMem entre procesos o TTL expirado).",
            job_id,
        )
        return
    if status is not None:
        if status not in VALID_STATUSES:
            raise ValueError(f"Estado de job inválido: {status}")
        current["status"] = status
    if progress is not None:
        current["progress"] = max(0, min(100, int(progress)))
    if stage is not _MISSING:
        current["stage"] = stage
    if result is not _MISSING:
        current["result"] = result
    if error is not _MISSING:
        current["error"] = error
    current["updatedAt"] = timezone.now().isoformat()
    cache.set(_key(job_id), current, JOB_TTL_SECONDS)


def get_job(job_id: str) -> dict | None:
    """Lee el estado actual del job o None si expiró/no existe."""
    cached: dict | None = cache.get(_key(job_id))
    return cached
