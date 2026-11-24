"""Pruebas de auditoría: cadena de hash encadenada y verificación de integridad."""

import json

import pytest
from django.core.management import call_command

from apps.audit.models import AuditEvent
from apps.audit.services import compute_hash, record_audit_event, verify_chain

pytestmark = pytest.mark.django_db


def test_record_audit_event_encadena_hash(examiner_user):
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
    esperado = compute_hash(
        primero.hash_chain,
        {
            "action": segundo.action,
            "actor": segundo.actor.username,
            "payload": segundo.payload,
            "resource_id": segundo.resource_id,
            "resource_type": segundo.resource_type,
            "target": segundo.target,
            "timestamp": segundo.timestamp.isoformat(),
        },
    )
    assert segundo.hash_chain == esperado


def test_verify_chain_ok(examiner_user):
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1", actor=examiner_user)
    record_audit_event(action="LOGIN", resource_type="user", resource_id="2", actor=examiner_user)
    record_audit_event(action="LOGIN", resource_type="user", resource_id="3", actor=examiner_user)
    assert verify_chain() == (True, 3, None)


def test_verify_chain_detecta_alteracion(examiner_user):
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

    AuditEvent.objects.filter(pk=evento.pk).update(payload={"aiConfidence": 10.0})
    ok, total, first_broken = verify_chain()
    assert ok is False
    assert total == 3
    assert first_broken == evento.pk


def test_command_verify_audit_chain_exitoso(capsys):
    """call_command verify_audit_chain con cadena íntegra -> sin SystemExit."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1")
    record_audit_event(action="LOGIN", resource_type="user", resource_id="2")
    call_command("verify_audit_chain")
    captured = capsys.readouterr()
    assert "CADENA VÁLIDA" in captured.out


def test_command_verify_audit_chain_exit_code_1_al_alterar(capsys):
    """Comando termina con SystemExit(1) cuando la cadena está rota."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="1")
    evento = record_audit_event(action="LOGIN", resource_type="user", resource_id="2")
    AuditEvent.objects.filter(pk=evento.pk).update(target="MANIPULADO")

    with pytest.raises(SystemExit) as excinfo:
        call_command("verify_audit_chain")
    assert excinfo.value.code == 1
    captured = capsys.readouterr()
    assert "CADENA INVÁLIDA" in captured.out


def test_compute_hash_determinista():
    data = {"action": "LOGIN", "actor": "sistema", "payload": {"k": 1}}
    h1 = compute_hash("prev", data)
    h2 = compute_hash("prev", {"payload": {"k": 1}, "actor": "sistema", "action": "LOGIN"})
    assert h1 == h2 and len(h1) == 64


def test_actor_null_guarda_sistema(examiner_user):
    evento = record_audit_event(action="ANALYSIS_COMPLETED", resource_type="exam", resource_id="x")
    assert evento.actor is None
    datos = json.loads(json.dumps(evento.payload))
    assert datos == {}
