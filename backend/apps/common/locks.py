"""Candados lógicos distribuidos sobre la cache del proyecto (Redis en producción).

Implementan la semántica SETNX con TTL vía `cache.add` (atómico en Redis y en
LocMemCache) y liberación verificando el token del dueño. Se usan para
serializar operaciones que no deben ejecutarse dos veces en paralelo:

- `analysis:{exam_id}`  -> análisis de IA de un expediente (TTL 600 s).
- `retrain`             -> re-entrenamiento global (TTL 2 h).

Trade-off documentado (docs/DEPLOYMENT.md): si la cache cae, el candado se
degrada a "sin exclusión" (se permite la operación y se registra warning); y si
el proceso dueño muere, el TTL es la red de seguridad que libera el candado.
"""

import logging
import secrets
from typing import Any

from django.core.cache import cache

logger = logging.getLogger("ocpi.locks")

_LOCK_PREFIX = "lock:"


def acquire_lock(name: str, ttl_seconds: int) -> str | None:
    """Adquiere el candado `name` por `ttl_seconds`.

    Devuelve el token del dueño si se obtuvo (o si se degradó por caída de
    cache), o None si otro proceso lo posee. `cache.add` es SETNX: solo el
    primer llamador inserta la clave.
    """
    token = secrets.token_hex(16)
    key = f"{_LOCK_PREFIX}{name}"
    try:
        acquired: Any = cache.add(key, token, ttl_seconds)
    except Exception:  # pragma: no cover - depende del backend de cache activo
        logger.warning(
            "Cache no disponible para el candado %s; se ejecuta sin exclusión "
            "(degradado). Verifique Redis en producción.",
            name,
            exc_info=True,
        )
        return token
    return token if acquired else None


def release_lock(name: str, token: str | None) -> None:
    """Libera el candado `name` solo si `token` sigue siendo el dueño.

    La comprobación get-compare-delete no es atómica: el TTL del candado es la
    protección definitiva contra liberaciones de un dueño ya caducado.
    """
    if not token:
        return
    key = f"{_LOCK_PREFIX}{name}"
    try:
        if cache.get(key) == token:
            cache.delete(key)
    except Exception:  # pragma: no cover - depende del backend de cache activo
        logger.warning(
            "Cache no disponible al liberar el candado %s; expirará por TTL.",
            name,
            exc_info=True,
        )
