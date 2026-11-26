"""Infraestructura de jobs asíncronos para el polling del frontend.

El frontend consulta GET /api/v1/jobs/{jobId} cada 2 segundos. El estado del
job se guarda en cache (Redis en producción, LocMem en dev) con la forma del
contrato JobStatus:

    {job_id, status: QUEUED|RUNNING|DONE|FAILED, progress, stage?, result?, error?}

Nota: `result` se almacena con claves camelCase ({examId, aiConfidence}) para
respetar el contrato sin transformaciones adicionales.
"""

import uuid
from typing import Any

from django.core.cache import cache

JOB_TTL_SECONDS = 60 * 60 * 24  # 24 h
_MISSING = object()

VALID_STATUSES = ("QUEUED", "RUNNING", "DONE", "FAILED")


def _key(job_id: str) -> str:
    return f"job:{job_id}"


def create_job(stage: str = "En cola") -> str:
    """Crea un job QUEUED con progreso 0 y devuelve su identificador."""
    job_id = uuid.uuid4().hex
    register_job(job_id, stage=stage)
    return job_id


def register_job(job_id: str, *, stage: str = "En cola") -> None:
    """Inicializa el estado de un job con un id ya decidido (p. ej. el PK de una tarea)."""
    cache.set(
        _key(job_id),
        {
            "job_id": str(job_id),
            "status": "QUEUED",
            "progress": 0,
            "stage": stage,
            "result": None,
            "error": None,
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
    cache.set(_key(job_id), current, JOB_TTL_SECONDS)


def get_job(job_id: str) -> dict | None:
    """Lee el estado actual del job o None si expiró/no existe."""
    cached: dict | None = cache.get(_key(job_id))
    return cached
