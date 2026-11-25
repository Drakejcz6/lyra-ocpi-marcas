"""Cifrado de PII en reposo (AES-256-GCM) con keyring multi-versión.

Hallazgo 5 — envelope encryption simplificada para rotar la clave SIN pérdida
de datos y SIN ventana de re-cifrado silencioso.

Formato de almacenamiento::

    v<N>:<base64url(nonce[12] + ciphertext + tag[16])>

- `vN` identifica la GENERACIÓN de la clave que cifró el valor (N incrementa
  en cada rotación documentada: v1 -> v2 -> ...).
- Valores históricos SIN prefijo (anteriores al hallazgo 5) se interpretan
  como generación `v1` (LEGACY_VERSION); la migración de backfill
  `common.0001_pii_v1_prefix_backfill` los normaliza de forma idempotente.

Keyring en settings (leído EN CADA LLAMADA, sin cache: el comando de rotación
instala el keyring en memoria con `override_settings` y los tests también):

- `PII_ENCRYPTION_KEY_CURRENT`: clave de cifrado vigente (si no está definida
  se usa la variable histórica `PII_ENCRYPTION_KEY` — compatibilidad con los
  despliegues previos a la primera rotación).
- `PII_ENCRYPTION_KEY_PREVIOUS`: clave de la generación N-1 (opcional; solo
  necesaria mientras existan datos sin re-cifrar; se elimina tras el período
  de convivencia documentado en DEPLOYMENT §4.4).
- `PII_KEY_VERSION_CURRENT`: entero N de la generación vigente (default 1).

Reglas (invariantes que los tests de rotación verifican):

- `encrypt_pii` SIEMPRE cifra con la clave CURRENT y antepone `vN:`.
- `decrypt_pii` lee el prefijo y elige clave: K == N -> CURRENT, K == N-1 ->
  PREVIOUS. Cualquier otra generación (incluida PREVIOUS ausente) levanta
  `PIIKeyVersionError`: NUNCA silencioso. `InvalidTag` (ciphertext corrupto o
  clave equivocada) se propaga tal cual: es un error de integridad, no de
  configuración.
"""

import base64
import os
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

_NONCE_BYTES = 12
_KEY_BYTES = 32
LEGACY_VERSION = 1

_VERSION_PREFIX = re.compile(r"^v(\d+):")


class PIIConfigurationError(RuntimeError):
    """Clave PII ausente o inválida (debe ser base64 de exactamente 32 bytes)."""


class PIIKeyVersionError(RuntimeError):
    """El dato pertenece a una generación de clave ausente en el keyring."""


def has_version_prefix(value: str) -> bool:
    """True si el valor lleva prefijo de generación `vN:`.

    El `:` no aparece en base64 (urlsafe ni estándar), así que el patrón
    `v<dígitos>:` es inequívoco: jamás colisiona con un ciphertext puro.
    """
    return _VERSION_PREFIX.match(value or "") is not None


def decode_key(raw: str, *, label: str = "clave PII") -> bytes:
    """Valida y decodifica una clave base64 (urlsafe o estándar) de 32 bytes."""
    cleaned = (raw or "").strip()
    if not cleaned:
        raise PIIConfigurationError(f"{label}: la clave no puede estar vacía.")
    try:
        key = base64.urlsafe_b64decode(cleaned + "=" * (-len(cleaned) % 4))
    except ValueError as exc:  # binascii.Error es subclase de ValueError
        raise PIIConfigurationError(f"{label}: no es base64 válido ({exc}).") from exc
    if len(key) != _KEY_BYTES:
        raise PIIConfigurationError(
            f"{label}: debe ser base64 de {_KEY_BYTES} bytes (recibidos {len(key)})."
        )
    return key


def current_key_raw() -> str:
    """Clave CURRENT tal cual (sin validar): CURRENT o, por compatibilidad, PII_ENCRYPTION_KEY."""
    legacy = getattr(settings, "PII_ENCRYPTION_KEY", "") or ""
    current = getattr(settings, "PII_ENCRYPTION_KEY_CURRENT", "") or ""
    return (current or legacy).strip()


def previous_key_raw() -> str:
    """Clave PREVIOUS tal cual (sin validar; vacía si no está configurada)."""
    return (getattr(settings, "PII_ENCRYPTION_KEY_PREVIOUS", "") or "").strip()


def current_version() -> int:
    """Generación vigente N (settings.PII_KEY_VERSION_CURRENT, default 1)."""
    return int(getattr(settings, "PII_KEY_VERSION_CURRENT", 1))


def _keyring() -> tuple[int, dict[int, bytes]]:
    """(versión vigente, mapa generación->clave) desde settings, sin cache.

    PREVIOUS solo se registra como generación N-1 si N >= 2: en v1 la variable
    PREVIOUS no tiene sentido (no hay generación 0).
    """
    version = current_version()
    if not current_key_raw():
        raise PIIConfigurationError(
            "No hay clave PII configurada: defina PII_ENCRYPTION_KEY_CURRENT "
            "(o la variable histórica PII_ENCRYPTION_KEY)."
        )
    keys: dict[int, bytes] = {version: decode_key(current_key_raw(), label="clave CURRENT")}
    if version >= 2 and previous_key_raw():
        keys[version - 1] = decode_key(previous_key_raw(), label="clave PREVIOUS")
    return version, keys


def encrypt_pii(value: str) -> str:
    """Cifra SIEMPRE con la clave CURRENT; devuelve `vN:nonce||ciphertext||tag`."""
    if not value:
        return value
    version, keys = _keyring()
    nonce = os.urandom(_NONCE_BYTES)
    sealed = AESGCM(keys[version]).encrypt(nonce, value.encode("utf-8"), None)
    return f"v{version}:{base64.urlsafe_b64encode(nonce + sealed).decode('ascii')}"


def decrypt_pii(token: str) -> str:
    """Descifra `vK:...` eligiendo la clave de la generación K.

    Valores legacy sin prefijo se tratan como v1. Errores explícitos:
    - `PIIKeyVersionError` si K no está en el keyring (típicamente: datos vN-1
      sin `PII_ENCRYPTION_KEY_PREVIOUS` configurada — jamás se silencia).
    - `InvalidTag` (cryptography) si el ciphertext está corrupto o la clave de
      esa generación es incorrecta: se propaga sin envolver.
    """
    if not token:
        return token
    match = _VERSION_PREFIX.match(token)
    if match is not None:
        data_version = int(match.group(1))
        blob = token[match.end() :]
    else:
        data_version, blob = LEGACY_VERSION, token
    version, keys = _keyring()
    key = keys.get(data_version)
    if key is None:
        hint = (
            "PII_ENCRYPTION_KEY_PREVIOUS no está configurada"
            if data_version == version - 1
            else "generación fuera del keyring"
        )
        ring = ", ".join(f"v{v}" for v in sorted(keys))
        raise PIIKeyVersionError(
            f"El dato pertenece a la generación v{data_version} ({hint}); "
            f"keyring vigente: CURRENT = v{version} ({ring}). Configure la "
            "clave de esa generación o re-cifre los datos (rotate_pii_key)."
        )
    sealed = base64.urlsafe_b64decode(blob + "=" * (-len(blob) % 4))
    nonce, ciphertext = sealed[:_NONCE_BYTES], sealed[_NONCE_BYTES:]
    plain = AESGCM(key).decrypt(nonce, ciphertext, None)
    return plain.decode("utf-8")
