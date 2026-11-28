"""Idempotencia de escritura para los endpoints POST críticos del contrato.

Decorador `@idempotent(scope=..., required=...)` para métodos de APIView:

- Lee el header `Idempotency-Key` (UUID v4 generado por el frontend por envío).
- Calcula SHA-256 de (scope + user_id + cuerpo canónico).
- Si la cache (Redis en producción) ya guarda una respuesta para esa clave:
    * hash igual      -> devuelve la respuesta guardada con
                         `X-Idempotent-Replay: true` (reintento de red).
    * hash distinto   -> 409 `IDEMPOTENCY_CONFLICT` (reuso indebido de clave).
- Si no existe, ejecuta la vista y guarda la respuesta solo si es 2xx.
- Con `required=True` (POST /decision, /feedback, /batch), la clave ausente
  devuelve 400 `IDEMPOTENCY_KEY_REQUIRED`.

Configuración (config/settings/base.py):
- `IDEMPOTENCY_ENABLED` (default True): interruptor de emergencia.
- `IDEMPOTENCY_TTL_SECONDS` (default 86400): vida de las entradas en cache.

Trade-off documentado (docs/DEPLOYMENT.md): si Redis se vacía, las claves se
pierden y un reintento podría duplicar la operación; Redis debe correr con
persistencia (AOF). Si Redis cae, la petición se ejecuta sin idempotencia y se
registra un warning (degradación controlada, nunca un 500 al cliente).
"""

from __future__ import annotations

import functools
import hashlib
import json
import logging
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.http import QueryDict
from rest_framework.response import Response

from apps.common.exceptions import ApiError

logger = logging.getLogger("ocpi.idempotency")

IDEMPOTENCY_HEADER = "Idempotency-Key"
REPLAY_HEADER = "X-Idempotent-Replay"

_MAX_KEY_LENGTH = 128


def canonical_payload(request: Any) -> str:
    """Serializa el cuerpo de la petición de forma canónica y estable.

    Soporta JSON (dict camelCase del frontend), form-encoded (QueryDict) y
    multipart (archivos representados por nombre+tamaño, nunca por contenido).
    Dos peticiones semánticamente idénticas producen la misma cadena.
    """
    data: Any = request.data
    if isinstance(data, QueryDict):
        data = {str(key): list(values) for key, values in data.lists()}
    return json.dumps(
        _normalize(data),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )


def _normalize(value: Any) -> Any:
    """Reduce el payload a tipos JSON estables (dicts ordenados, archivos a metadata)."""
    if isinstance(value, QueryDict):
        return {str(key): [_normalize(item) for item in values] for key, values in value.lists()}
    if isinstance(value, dict):
        return {
            str(key): _normalize(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    name = getattr(value, "name", None)
    size = getattr(value, "size", None)
    if name is not None and size is not None:  # File/UploadedFile sin importarlo
        return {"__file__": [str(name), int(size)]}
    return value


def _fingerprint(scope: str, user_id: str, payload: str) -> str:
    """SHA-256 de (scope | usuario | cuerpo canónico)."""
    material = f"{scope}|{user_id}|{payload}".encode()
    return hashlib.sha256(material).hexdigest()


def _cache_key(scope: str, idempotency_key: str) -> str:
    """Clave de cache por alcance: `idempotency:{scope}:{key}` (prefijo ocpi vía KEY_PREFIX)."""
    return f"idempotency:{scope}:{idempotency_key}"


def _encode_body(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)


def idempotent(*, scope: str, required: bool = False, ttl_seconds: int | None = None) -> Callable:
    """Decora el método POST de un APIView con idempotencia por clave de cliente.

    `required=True` exige el header (400 IDEMPOTENCY_KEY_REQUIRED si falta);
    con `required=False` el header es opcional pero se honra si está presente.
    """

    def decorator(method: Callable) -> Callable:
        @functools.wraps(method)
        def wrapper(view: Any, request: Any, *args: Any, **kwargs: Any) -> Response:
            enabled = bool(getattr(settings, "IDEMPOTENCY_ENABLED", True))
            ttl = ttl_seconds or int(getattr(settings, "IDEMPOTENCY_TTL_SECONDS", 86400))
            idempotency_key = (request.headers.get(IDEMPOTENCY_HEADER) or "").strip()
            idempotency_key = idempotency_key[:_MAX_KEY_LENGTH]

            if not enabled or not idempotency_key:
                if required and enabled:
                    raise ApiError(
                        code="IDEMPOTENCY_KEY_REQUIRED",
                        message="El header Idempotency-Key es obligatorio para esta operación.",
                        status_code=400,
                    )
                return method(view, request, *args, **kwargs)

            user_id = str(
                getattr(request.user, "pk", "") or getattr(request.user, "id", "") or "anon"
            )
            digest = _fingerprint(scope, user_id, canonical_payload(request))
            key = _cache_key(scope, idempotency_key)

            try:
                stored: Any = cache_get_safe(key)
            except Exception:  # Redis caído: degradar a ejecución directa
                logger.warning(
                    "Cache no disponible para idempotencia (scope=%s); se ejecuta sin "
                    "protección de reintentos.",
                    scope,
                    exc_info=True,
                )
                return method(view, request, *args, **kwargs)

            if stored is not None:
                if stored.get("hash") != digest:
                    raise ApiError(
                        code="IDEMPOTENCY_CONFLICT",
                        message=(
                            "La Idempotency-Key ya fue usada con un cuerpo distinto. "
                            "Genere una clave nueva (UUID v4) para esta petición."
                        ),
                        status_code=409,
                    )
                replay = Response(
                    json.loads(stored.get("body") or "{}"), status=int(stored.get("status", 200))
                )
                replay[REPLAY_HEADER] = "true"
                return replay

            response = method(view, request, *args, **kwargs)
            if isinstance(response, Response) and 200 <= response.status_code < 300:
                try:
                    cache_set_safe(
                        key,
                        {
                            "hash": digest,
                            "status": response.status_code,
                            "body": _encode_body(getattr(response, "data", {})),
                            "timestamp": timezone_now_iso(),
                        },
                        ttl,
                    )
                except Exception:  # la operación ya ocurrió: no fallar al cliente
                    logger.warning(
                        "No se pudo guardar la respuesta idempotente (scope=%s, key=%s).",
                        scope,
                        idempotency_key,
                        exc_info=True,
                    )
            return response

        return wrapper

    return decorator


# --- Accesos a cache aislados para testeabilidad y fallback controlado --------


def cache_get_safe(key: str) -> Any:
    """Lectura de cache; las subclases de test pueden simular fallos de Redis."""
    from django.core.cache import cache

    return cache.get(key)


def cache_set_safe(key: str, value: dict, ttl: int) -> None:
    """Escritura de cache con TTL; propaga excepciones para el fallback del decorador."""
    from django.core.cache import cache

    cache.set(key, value, ttl)


def timezone_now_iso() -> str:
    """Timestamp ISO-8601 de la entrada (trazabilidad en la cache)."""
    from django.utils import timezone

    return timezone.now().isoformat()


# --- Parámetros OpenAPI compartidos por los endpoints idempotentes -------------


def idempotency_header_parameter(*, required: bool) -> Any:
    """Parámetro de schema para el header Idempotency-Key (formato uuid)."""
    from drf_spectacular.types import OpenApiTypes
    from drf_spectacular.utils import OpenApiParameter

    return OpenApiParameter(
        name=IDEMPOTENCY_HEADER,
        type=OpenApiTypes.UUID,
        location=OpenApiParameter.HEADER,
        required=required,
        description=(
            "UUID v4 generado por el cliente para CADA intento de envío. Un reintento "
            "con la misma clave y el mismo cuerpo devuelve la respuesta original "
            "(X-Idempotent-Replay: true); la misma clave con un cuerpo distinto "
            "devuelve 409 IDEMPOTENCY_CONFLICT."
        ),
    )


def replay_header_parameter() -> Any:
    """Parámetro de schema para el header de respuesta X-Idempotent-Replay."""
    from drf_spectacular.types import OpenApiTypes
    from drf_spectacular.utils import OpenApiParameter

    return OpenApiParameter(
        name=REPLAY_HEADER,
        type=OpenApiTypes.STR,
        location=OpenApiParameter.HEADER,
        response=True,
        description="Valor 'true' cuando la respuesta es una repetición cacheada de un reintento.",
    )
