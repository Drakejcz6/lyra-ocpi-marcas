"""Campo de modelo para PII cifrada en reposo con AES-256-GCM.

Fernet (AES-128) no cumple el requisito AES-256; por eso se implementa el
cifrado directamente con AESGCM de `cryptography`: nonce de 12 bytes aleatorio
+ clave de 32 bytes (PII_ENCRYPTION_KEY, urlsafe base64).

Limitación documentada: los campos cifrados NO son filtrables/buscables por la
base de datos; por eso se aplican solo a PII no consultada por filtros
(Applicant.documento/email/telefono). Campos únicos como User.email quedan en
texto plano protegidos por la seguridad a nivel de BD/disco (documentado en
el README).
"""

import base64
import logging
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.db import models

logger = logging.getLogger("ocpi.pii")


class PIIConfigurationError(RuntimeError):
    """Se intentó cifrar PII sin una clave válida de 32 bytes."""


def _load_key() -> bytes:
    """Devuelve la clave AES-256 desde settings; valida longitud exacta."""
    raw = settings.PII_ENCRYPTION_KEY
    if not raw:
        raise PIIConfigurationError(
            "PII_ENCRYPTION_KEY no está configurada: es obligatoria para cifrar PII."
        )
    key = base64.urlsafe_b64decode(raw.encode("ascii"))
    if len(key) != 32:
        raise PIIConfigurationError("PII_ENCRYPTION_KEY debe ser base64 de 32 bytes (AES-256).")
    return key


def encrypt_pii(value: str) -> str:
    """Cifra texto con AES-256-GCM y devuelve nonce||ciphertext en base64."""
    nonce = os.urandom(12)
    sealed = AESGCM(_load_key()).encrypt(nonce, value.encode("utf-8"), None)
    return base64.urlsafe_b64encode(nonce + sealed).decode("ascii")


def decrypt_pii(token: str) -> str:
    """Descifra un valor emitido por encrypt_pii; lanza InvalidTag si corrompido."""
    blob = base64.urlsafe_b64decode(token.encode("ascii"))
    nonce, ciphertext = blob[:12], blob[12:]
    plain = AESGCM(_load_key()).decrypt(nonce, ciphertext, None)
    return plain.decode("utf-8")


class AESGCMEncryptedField(models.CharField):
    """CharField que cifra su contenido con AES-256-GCM antes de persistir."""

    description = "Texto cifrado en reposo con AES-256-GCM"

    def get_prep_value(self, value: Any) -> str | None:
        """Cifra el valor antes de enviarlo a la base de datos."""
        if value in (None, ""):
            return value
        return encrypt_pii(str(value))

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> str | None:
        """Descifra al leer; si falla, devuelve el crudo y registra advertencia."""
        if value in (None, ""):
            return value
        try:
            return decrypt_pii(value)
        except Exception:  # noqa: BLE001 - valor corrupto/legado no debe tumbar la API
            logger.warning("No se pudo descifrar un valor PII; se devuelve crudo.")
            return value
