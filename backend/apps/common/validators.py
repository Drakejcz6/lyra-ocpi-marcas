"""Validación profunda de archivos subidos: magic bytes + tamaño (hallazgo P2.3).

El Content-Type de una petición multipart es AUTO-DECLARADO por el cliente:
cualquier cliente (o atacante) puede enviar un ejecutable rotulado como
`application/pdf`. La validación por extensión (lista blanca) tampoco basta:
un `trojan.pdf` puede ser un PE/EXE. Este módulo verifica el CONTENIDO real
con libmagic (`python-magic`) contra los formatos permitidos (PDF, PNG, JPEG)
y la coherencia extensión↔contenido↔MIME declarado.

- Rechazo: `ApiError(400, INVALID_FILE_TYPE)` (magic difiere del MIME
  declarado o de la extensión; contenido fuera de la lista blanca; archivo
  vacío) y `ApiError(400, VALIDATION)` para tamaño (> UPLOAD_MAX_MB).
- Integraciones: `BatchUploadSerializer` (POST /batch multipart) y el
  `FileField` `document` de `documents.PowerValidation` (validador de modelo:
  cubre el admin de Django y cualquier vía futura que pase por `full_clean`).
- Extensión antivirus (opcional, NO activa por defecto): hook a ClamAV vía
  clamd documentado en docs/DEPLOYMENT.md §3 — la intranet OCPI no garantiza
  un clamd en el host, así que el rechazo duro es por magic bytes.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import File

from apps.common.exceptions import ApiError

logger = logging.getLogger("ocpi.uploads")

try:  # python-magic sobre libmagic (imagen Docker: apt libmagic1)
    import magic as _magic
except ImportError:  # pragma: no cover - la imagen oficial incluye libmagic1
    _magic = None  # type: ignore[assignment]  # fallback: tabla de firmas

# Formatos permitidos (regla de negocio del pipeline de solicitudes: PDF/PNG/JPG).
ALLOWED_UPLOAD_MIMES: frozenset[str] = frozenset({"application/pdf", "image/png", "image/jpeg"})

_EXTENSION_BY_MIME: dict[str, frozenset[str]] = {
    "application/pdf": frozenset({".pdf"}),
    "image/png": frozenset({".png"}),
    "image/jpeg": frozenset({".jpg", ".jpeg"}),
}

# Firmas mínimas de los formatos permitidos: fallback DOCUMENTADO para entornos
# sin libmagic (semántica equivalente para los 3 formatos: detecta la firma
# exacta o rechaza). El comportamiento autoritativo en producción es libmagic
# (la imagen del proyecto SIEMPRE instala libmagic1, ver Dockerfile).
_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)

# MIMEs "sin declaración" de clientes legítimos: no se comparan con el
# detectado (todo cliente que no reconozca la extensión envía octet-stream).
_GENERIC_MIMES: frozenset[str] = frozenset({"application/octet-stream", ""})

_HEADER_BYTES = 8192  # libmagic clasifica con los primeros KB


def detect_mime(header: bytes) -> str:
    """MIME por contenido (libmagic); tabla de firmas si libmagic no está."""
    if _magic is not None:
        detected: str = _magic.from_buffer(header, mime=True)
        return detected
    for signature, mime in _SIGNATURES:
        if header.startswith(signature):
            return mime
    return "application/octet-stream"


def validate_upload_file(
    uploaded: File, *, allowed_mimes: frozenset[str] = ALLOWED_UPLOAD_MIMES
) -> str:
    """Valida tamaño + magic bytes + coherencia de un archivo subido.

    Devuelve el MIME detectado. Lanza:

    - `ApiError(400, VALIDATION)`: tamaño > `UPLOAD_MAX_MB` (configurable).
    - `ApiError(400, INVALID_FILE_TYPE)`: archivo vacío, contenido fuera de la
      lista blanca, extensión que no coincide con el contenido detectado, o
      MIME declarado por el cliente que difiere del real (salvo genéricos).
    """
    max_mb = int(getattr(settings, "UPLOAD_MAX_MB", 10))
    size = int(getattr(uploaded, "size", 0) or 0)
    name = getattr(uploaded, "name", "") or ""
    if size <= 0:
        raise ApiError(
            "INVALID_FILE_TYPE",
            "El archivo está vacío o no se recibió contenido.",
            400,
        )
    if size > max_mb * 1024 * 1024:
        raise ApiError(
            "VALIDATION",
            f"El archivo '{name}' supera el máximo de {max_mb} MB permitido.",
            400,
        )

    uploaded.seek(0)  # posición 0: el parser puede haber avanzado el stream
    header = uploaded.read(_HEADER_BYTES)
    uploaded.seek(0)
    detected = detect_mime(header)

    if detected not in allowed_mimes:
        declared = _declared_mime(uploaded)
        logger.warning(
            "Upload rechazado por magic bytes (nombre=%s declarado=%s detectado=%s, %s bytes)",
            name,
            declared or "n/d",
            detected,
            size,
        )
        raise ApiError(
            "INVALID_FILE_TYPE",
            "El contenido del archivo no corresponde a un formato permitido (PDF, PNG o JPG).",
            400,
        )

    ext = os.path.splitext(name.lower())[1]
    if ext not in _EXTENSION_BY_MIME.get(detected, frozenset()):
        raise ApiError(
            "INVALID_FILE_TYPE",
            f"La extensión '{ext or '(sin nombre)'}' no coincide con el contenido "
            f"detectado ({detected}).",
            400,
        )

    declared = _declared_mime(uploaded)
    if declared and declared not in _GENERIC_MIMES and declared != detected:
        raise ApiError(
            "INVALID_FILE_TYPE",
            "El tipo declarado no coincide con el contenido del archivo.",
            400,
        )
    return detected


def _declared_mime(uploaded: File) -> str:
    """MIME declarado por el cliente (Content-Type del part), sin parámetros."""
    raw = getattr(uploaded, "content_type", "") or ""
    return raw.split(";")[0].strip().lower()


def validate_document_file(value: Any) -> None:
    """Validador de FileField para `documents.PowerValidation.document`.

    Traduce `ApiError` a `django.core.exceptions.ValidationError` (el contrato
    de validadores de modelo): cubre el admin de Django y cualquier vía futura
    que pase por `full_clean`/ModelSerializer. Sin archivo (None/empty) no
    valida — el campo es null=True/blank=True.
    """
    if not value:
        return
    try:
        validate_upload_file(value)
    except ApiError as exc:
        raise DjangoValidationError(exc.message) from exc
