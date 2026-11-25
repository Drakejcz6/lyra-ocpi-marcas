"""Campo de modelo para PII cifrada en reposo con AES-256-GCM (keyring vN).

El cifrado/descifrado vive en `apps.common.crypto` (hallazgo 5): formato de
almacenamiento `vN:<base64url(nonce||ciphertext||tag)>`, keyring multi-versión
en settings (`PII_ENCRYPTION_KEY_CURRENT` / `PII_ENCRYPTION_KEY_PREVIOUS` /
`PII_KEY_VERSION_CURRENT`) y errores explícitos de generación. Este módulo
solo adapta el campo de modelo:

- `get_prep_value` cifra SIEMPRE con la clave CURRENT (prefijo `vN`).
- `from_db_value` descifra eligiendo la clave por el prefijo del dato
  (valores legacy sin prefijo = v1; ver `crypto.decrypt_pii`).

Limitación documentada: los campos cifrados NO son filtrables/buscables por la
base de datos; por eso se aplican solo a PII no consultada por filtros
(Applicant.tax_id, Representative.document_id). Campos únicos como User.email
quedan en texto plano protegidos por la seguridad a nivel de BD/disco
(documentado en el README).
"""

import logging
from typing import Any

from django.db import models

from apps.common.crypto import (  # noqa: F401 - re-export para compatibilidad
    PIIConfigurationError,
    decrypt_pii,
    encrypt_pii,
)

logger = logging.getLogger("ocpi.pii")


class AESGCMEncryptedField(models.CharField):
    """CharField que cifra su contenido con AES-256-GCM antes de persistir."""

    description = "Texto cifrado en reposo con AES-256-GCM (keyring multi-versión)"

    def get_prep_value(self, value: Any) -> str | None:
        """Cifra el valor antes de enviarlo a la base de datos (clave CURRENT)."""
        if value in (None, ""):
            return None if value is None else ""
        return encrypt_pii(str(value))

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> str | None:
        """Descifra al leer (clave según el prefijo del dato); si falla, devuelve
        el crudo y registra advertencia — la API nunca se tumba por un dato
        corrupto, pero el comando de rotación descifra ESTRICTO (ver crypto)."""
        if value in (None, ""):
            return None if value is None else ""
        try:
            return decrypt_pii(str(value))
        except Exception:  # noqa: BLE001 - valor corrupto/legado no debe tumbar la API
            logger.warning("No se pudo descifrar un valor PII; se devuelve crudo.")
            return str(value)
