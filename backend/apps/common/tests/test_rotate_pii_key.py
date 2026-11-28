"""Pruebas de la rotación de la clave PII con keyring multi-versión (hallazgo 5).

Estado de partida de cada test: keyring v1 (KEY1) y 50 Applicant + 50
Representative con PII cifrada bajo `v1:`. La rotación se ejecuta contra
PostgreSQL real o SQLite (guardas de portabilidad del hallazgo 4: el comando
lee/escribe por SQL parametrizado portable). Los valores crudos se leen SIEMPRE
por `cursor()` (desde Django 2.0, `values_list` aplica `from_db_value` y
devolvería el texto plano — ver nota en `_raw_values`).

Notas de diseño verificadas aquí:
- El comando re-cifra por batches atómicos (savepoint dentro del test) y un
  fallo de fila revierte el batch SIN estado parcial (exit 1 vía CommandError).
- El keyring en memoria del comando (override_settings anidado) mapea
  v1 -> PREVIOUS para descifrar y v2 -> CURRENT para re-cifrar.
- La auditoría registra el evento `PII_KEY_ROTATED` tras una rotación exitosa.
"""

import base64
import importlib
import os
from io import StringIO

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.apps import apps as real_apps
from django.core.management import CommandError, call_command
from django.db import connection
from django.test.utils import override_settings

from apps.audit.models import AuditEvent
from apps.common import crypto
from apps.common.management.commands.rotate_pii_key import Command
from apps.exams.models import Applicant, Representative
from apps.exams.tests.factories import ApplicantFactory, RepresentativeFactory

pytestmark = pytest.mark.django_db

KEY1 = base64.b64encode(bytes(range(32))).decode("ascii")  # generación v1
KEY2 = base64.b64encode(bytes(range(32, 64))).decode("ascii")  # generación v2


def _keyring(current: str, previous: str = "", version: int = 1):  # type: ignore[no-untyped-def]
    """override_settings del keyring PII (anidable con el del comando)."""
    return override_settings(
        PII_ENCRYPTION_KEY_CURRENT=current,
        PII_ENCRYPTION_KEY_PREVIOUS=previous,
        PII_KEY_VERSION_CURRENT=version,
    )


@pytest.fixture
def v1_keyring():  # type: ignore[no-untyped-def]
    """Keyring v1 vigente durante el test (KEY1 como CURRENT)."""
    with _keyring(KEY1):
        yield KEY1


def _seed(rows: int = 50) -> None:
    """50 Applicant + 50 Representative con PII no vacía (se cifra al crear)."""
    ApplicantFactory.create_batch(rows)
    RepresentativeFactory.create_batch(rows)


def _raw_values(model, field: str) -> list[str]:  # type: ignore[no-untyped-def]
    """Valores CRUDOS de la columna por SQL directo.

    NOTA: desde Django 2.0 `values_list()` TAMBIÉN aplica `from_db_value`
    (devolvería el texto plano descifrado); por eso el comando de rotación y
    este helper leen por `cursor()` — único camino garantizado al valor crudo.
    """
    field_obj = model._meta.get_field(field)
    table, column = model._meta.db_table, field_obj.column
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL AND {column} <> ''"
        )
        return [row[0] for row in cursor.fetchall()]


def _plaintexts(model, field: str) -> list[str]:  # type: ignore[no-untyped-def]
    """Valores DESCIFRADOS (acceso por instancia: aplica from_db_value)."""
    return sorted(getattr(obj, field) for obj in model.objects.all())


# ------------------------------------------------------------- 1. happy path


def test_rotate_happy_path(v1_keyring):  # type: ignore[no-untyped-def]
    """50+50 filas v1 -> v2: prefijo nuevo, texto plano preservado, auditoría."""
    _seed()
    plain_applicants = _plaintexts(Applicant, "tax_id")
    plain_reps = _plaintexts(Representative, "document_id")
    assert all(r.startswith("v1:") for r in _raw_values(Applicant, "tax_id"))

    out = StringIO()
    call_command("rotate_pii_key", new_key=KEY2, batch_size=20, stdout=out)
    log = out.getvalue()
    assert "Rotación completada" in log
    assert "v2" in log
    assert "ACCIÓN MANUAL" in log  # el .env NO lo toca el comando

    assert all(r.startswith("v2:") for r in _raw_values(Applicant, "tax_id"))
    assert all(r.startswith("v2:") for r in _raw_values(Representative, "document_id"))

    # Descifrar con el keyring v2 (CURRENT) funciona; PREVIOUS (v1) queda de
    # respaldo para datos antiguos (compatibilidad, ver test 5).
    with _keyring(KEY2, previous=KEY1, version=2):
        assert _plaintexts(Applicant, "tax_id") == plain_applicants
        assert _plaintexts(Representative, "document_id") == plain_reps

    assert AuditEvent.objects.filter(action="PII_KEY_ROTATED").exists()


# ---------------------------------------------------------------- 2. dry-run


def test_rotate_dry_run(v1_keyring):  # type: ignore[no-untyped-def]
    """--dry-run cuenta filas y valida la clave SIN modificar la BD."""
    _seed()
    raw_before = _raw_values(Applicant, "tax_id")
    plain_before = _plaintexts(Applicant, "tax_id")

    out = StringIO()
    call_command("rotate_pii_key", new_key=KEY2, dry_run=True, stdout=out)
    log = out.getvalue()
    assert "DRY-RUN" in log
    assert "v1: 50 filas" in log

    assert _raw_values(Applicant, "tax_id") == raw_before  # sin escritura
    assert all(r.startswith("v1:") for r in _raw_values(Representative, "document_id"))
    with _keyring(KEY1):
        assert _plaintexts(Applicant, "tax_id") == plain_before


# --------------------------------------------------------------- 3. clave inválida


def test_rotate_invalid_key(v1_keyring):  # type: ignore[no-untyped-def]
    """Claves inválidas (no b64, <32 bytes, idéntica a CURRENT) -> error claro."""
    raw_before = _raw_values(Applicant, "tax_id")

    with pytest.raises(CommandError, match="base64"):
        call_command("rotate_pii_key", new_key="esto-no-es-base64!!!")
    with pytest.raises(CommandError, match="32 bytes"):
        call_command("rotate_pii_key", new_key=base64.b64encode(b"corta").decode())
    with pytest.raises(CommandError, match="idéntica"):
        call_command("rotate_pii_key", new_key=KEY1)
    with pytest.raises(CommandError, match="batch-size"):
        call_command("rotate_pii_key", new_key=KEY2, batch_size=0)
    # dry-run TAMBIÉN valida la clave (sin escribir)
    with pytest.raises(CommandError):
        call_command("rotate_pii_key", new_key="esto-no-es-base64!!!", dry_run=True)

    # La BD queda intacta ante cualquier intento fallido.
    assert _raw_values(Applicant, "tax_id") == raw_before
    assert all(r.startswith("v1:") for r in _raw_values(Representative, "document_id"))


# ------------------------------------------------------- 4. fallo en mitad -> rollback


def test_rotate_mid_failure_rollback(v1_keyring, monkeypatch):  # type: ignore[no-untyped-def]
    """Fallo simulado en la fila 30 -> batch completo revertido y exit 1."""
    _seed()
    plain_applicants = _plaintexts(Applicant, "tax_id")
    plain_reps = _plaintexts(Representative, "document_id")

    original_decrypt = crypto.decrypt_pii
    calls = {"count": 0}

    def flaky_decrypt(token: str) -> str:
        calls["count"] += 1
        if calls["count"] == 30:  # fila 30 del primer batch (batch=500 -> único)
            raise RuntimeError("fallo simulado en la fila 30")
        return original_decrypt(token)

    monkeypatch.setattr(crypto, "decrypt_pii", flaky_decrypt)

    with pytest.raises(CommandError, match="fallo simulado|batch"):
        call_command("rotate_pii_key", new_key=KEY2)

    # Consistencia total: NADA se escribió (batch único revertido entero).
    assert calls["count"] >= 30
    assert all(r.startswith("v1:") for r in _raw_values(Applicant, "tax_id"))
    assert all(r.startswith("v1:") for r in _raw_values(Representative, "document_id"))
    with _keyring(KEY1):
        assert _plaintexts(Applicant, "tax_id") == plain_applicants
        assert _plaintexts(Representative, "document_id") == plain_reps


# -------------------------------------- 5. compatibilidad: datos v1 tras rotar


def test_decrypt_old_version_after_rotation(v1_keyring):  # type: ignore[no-untyped-def]
    """Un dato v1 sigue siendo legible tras rotar a v2, vía PREVIOUS."""
    ApplicantFactory(tax_id="CU-LEGADO-V1")
    raw_v1 = _raw_values(Applicant, "tax_id")[0]
    assert raw_v1.startswith("v1:")

    call_command("rotate_pii_key", new_key=KEY2)

    # Tras la rotación TODA la tabla está en v2 (el comando re-cifra todo), así
    # que la compatibilidad v1 se demuestra descifrando el token crudo capturado.
    with _keyring(KEY2, previous=KEY1, version=2):
        assert crypto.decrypt_pii(raw_v1) == "CU-LEGADO-V1"


# ------------------------------------------- 6. PREVIOUS ausente -> error claro


def test_decrypt_fails_if_previous_missing(v1_keyring):  # type: ignore[no-untyped-def]
    """Sin PREVIOUS y con datos v1: PIIKeyVersionError explícito (no silencioso)."""
    ApplicantFactory(tax_id="CU-LEGADO-V2")
    raw_v1 = _raw_values(Applicant, "tax_id")[0]

    with (
        _keyring(KEY2, previous="", version=2),
        pytest.raises(crypto.PIIKeyVersionError, match="v1|PREVIOUS"),
    ):
        crypto.decrypt_pii(raw_v1)


# ------------------------------------------------------- complementarios


def test_decrypt_legacy_unprefixed_token(v1_keyring):  # type: ignore[no-untyped-def]
    """Un valor histórico SIN prefijo se descifra como v1 (tolerancia legacy)."""
    key1 = base64.b64decode(KEY1)
    nonce = os.urandom(12)
    legacy_token = base64.urlsafe_b64encode(
        nonce + AESGCM(key1).encrypt(nonce, b"CU-SIN-PREFIJO", None)
    ).decode("ascii")

    with _keyring(KEY1, version=1):
        assert crypto.decrypt_pii(legacy_token) == "CU-SIN-PREFIJO"


def test_backfill_migration_prefixes_legacy_rows_idempotent(v1_keyring):  # type: ignore[no-untyped-def]
    """La migración antepone v1: a los legacy, es idempotente y reversible."""
    backfill = importlib.import_module("apps.common.migrations.0001_pii_v1_prefix_backfill")
    _seed(rows=5)

    # Simula filas legacy: quita el prefijo que la fábrica dejó al cifrar.
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE exams_applicant SET tax_id = SUBSTR(tax_id, 4) WHERE SUBSTR(tax_id, 1, 3) = 'v1:'"
        )
        cursor.execute(
            "UPDATE exams_representative SET document_id = SUBSTR(document_id, 4) "
            "WHERE SUBSTR(document_id, 1, 3) = 'v1:'"
        )
    assert all(not crypto.has_version_prefix(r) for r in _raw_values(Applicant, "tax_id"))

    # Forward: prefija TODO lo legacy.
    backfill.prefix_v1(real_apps, None)
    raws = _raw_values(Applicant, "tax_id") + _raw_values(Representative, "document_id")
    assert raws and all(r.startswith("v1:") for r in raws)

    # Idempotente: una segunda pasada no duplica prefijos.
    snapshot = _raw_values(Applicant, "tax_id")
    backfill.prefix_v1(real_apps, None)
    assert _raw_values(Applicant, "tax_id") == snapshot

    # Reverse: retira SOLO v1:.
    backfill.unprefix_v1(real_apps, None)
    assert all(not crypto.has_version_prefix(r) for r in _raw_values(Applicant, "tax_id"))
    with _keyring(KEY1):
        first_plain = Applicant.objects.values_list("tax_id", flat=True).first()
        assert first_plain is not None and first_plain.startswith("CU-")


def test_command_discovers_encrypted_columns(v1_keyring):  # type: ignore[no-untyped-def]
    """El descubrimiento dinámico encuentra exactamente las columnas PII."""
    targets = Command._targets()
    assert [(model.__name__, field_name) for model, field_name in targets] == [
        ("Applicant", "tax_id"),
        ("Representative", "document_id"),
    ]
