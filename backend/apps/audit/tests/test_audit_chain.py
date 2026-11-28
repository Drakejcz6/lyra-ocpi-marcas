"""Pruebas de auditoría: cadena de hash encadenada y verificación de integridad.

La simulación de manipulación es vendor-aware: en PostgreSQL los triggers
append-only (`0002_audit_append_only`, hallazgo 3) bloquean el UPDATE directo,
así que la simulación se ejecuta con `SET LOCAL session_replication_role =
'replica'` — accesible solo a superusuario, que modela al atacante de máximos
privilegios contra quien protege la capa 1 (hash chain). En SQLite (suite por
defecto) no hay triggers y el UPDATE directo aplica tal cual.
"""

import json

import pytest
from django.core.management import call_command
from django.db import connection

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.audit.services import compute_hash, record_audit_event, verify_chain

pytestmark = pytest.mark.django_db


def _tamper_directly(event_pk: int, **fields: object) -> None:
    """Manipula un evento por encima de la capa 3 (triggers), como atacante
    con privilegios de BD máximos. Ver docstring del módulo."""
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL session_replication_role = 'replica'")
    AuditEvent.objects.filter(pk=event_pk).update(**fields)


def test_record_audit_event_encadena_hash(examiner_user: User) -> None:
    """Dos eventos consecutivos: el segundo encadena el hash del primero."""
    primero = record_audit_event(
        action="LOGIN",
        resource_type="user",
        resource_id=str(examiner_user.pk),
        actor=examiner_user,
        target=examiner_user.username,
        payload={"via": "password"},
    )
    segundo = record_audit_event(
        action="ANALYSIS_STARTED",
        resource_type="exam",
        resource_id="abc",
        actor=examiner_user,
        target="OS-2025-0001",
    )
    assert segundo.prev_hash == primero.hash_chain
    assert primero.prev_hash == ""
    actor = segundo.actor
    assert actor is not None
    esperado = compute_hash(
        primero.hash_chain,
        {
            "action": segundo.action,
            "actor": actor.username,
            "payload": segundo.payload,
            "resource_id": segundo.resource_id,
            "resource_type": segundo.resource_type,
            "target": segundo.target,
            "timestamp": segundo.timestamp.isoformat(),
        },
    )
    assert segundo.hash_chain == esperado


def test_verify_chain_ok(examiner_user: User) -> None:
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1", actor=examiner_user)
    record_audit_event(action="LOGIN", resource_type="user", resource_id="2", actor=examiner_user)
    record_audit_event(action="LOGIN", resource_type="user", resource_id="3", actor=examiner_user)
    assert verify_chain() == (True, 3, None)


def test_verify_chain_detecta_alteracion(examiner_user: User) -> None:
    """Alterar el payload de un evento rompe la cadena (primer pk corrupto)."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1", actor=examiner_user)
    evento = record_audit_event(
        action="ANALYSIS_COMPLETED",
        resource_type="exam",
        resource_id="2",
        actor=None,
        payload={"aiConfidence": 90.0},
    )
    record_audit_event(action="LOGIN", resource_type="user", resource_id="3", actor=examiner_user)

    _tamper_directly(evento.pk, payload={"aiConfidence": 10.0})
    ok, total, first_broken = verify_chain()
    assert ok is False
    assert total == 3
    assert first_broken == evento.pk


def test_command_verify_audit_chain_exitoso(capsys: pytest.CaptureFixture[str]) -> None:
    """call_command verify_audit_chain con cadena íntegra -> sin SystemExit."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1")
    record_audit_event(action="LOGIN", resource_type="user", resource_id="2")
    call_command("verify_audit_chain")
    captured = capsys.readouterr()
    assert "CADENA VÁLIDA" in captured.out


def test_command_verify_audit_chain_exit_code_1_al_alterar(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Comando termina con SystemExit(1) cuando la cadena está rota."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1")
    evento = record_audit_event(action="LOGIN", resource_type="user", resource_id="2")
    _tamper_directly(evento.pk, target="MANIPULADO")

    with pytest.raises(SystemExit) as excinfo:
        call_command("verify_audit_chain")
    assert excinfo.value.code == 1
    captured = capsys.readouterr()
    assert "CADENA INVÁLIDA" in captured.out


def test_compute_hash_determinista() -> None:
    data = {"action": "LOGIN", "actor": "sistema", "payload": {"k": 1}}
    h1 = compute_hash("prev", data)
    h2 = compute_hash("prev", {"payload": {"k": 1}, "actor": "sistema", "action": "LOGIN"})
    assert h1 == h2 and len(h1) == 64


def test_actor_null_guarda_sistema(examiner_user: User) -> None:
    evento = record_audit_event(action="ANALYSIS_COMPLETED", resource_type="exam", resource_id="x")
    assert evento.actor is None
    datos = json.loads(json.dumps(evento.payload))
    assert datos == {}
