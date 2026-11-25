"""Pruebas de la política append-only de auditoría (hallazgo 3).

Estrategia declarada: la suite corre sobre SQLite en memoria
(`config/settings/test.py`); los triggers plpgsql no aplican allí, así que
las pruebas de DDL/BD llevan `@pytest.mark.postgres_only` y se saltan
automáticamente cuando `connection.vendor != "postgresql"` (hook en
`conftest.py`; la migración completa de la suite a PostgreSQL real se
coordina con el hallazgo 4). Las guardas ORM (`save`/`delete` del modelo)
son vendor-agnósticas y corren siempre.

Nota para el hallazgo 4: al migrar la suite a PostgreSQL, los tests
existentes que simulan manipulación con `AuditEvent.objects...update()`
(`test_audit_chain.py`) deben simularla con SQL crudo bajo
`session_replication_role = replica` (solo superusuario) o desactivando el
trigger en el savepoint del test: el trigger los bloquearía correctamente.
"""

import pytest
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction

from apps.audit.constants import NO_DELETE_TRIGGER, NO_UPDATE_TRIGGER
from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event

pytestmark = pytest.mark.django_db


# ------------------------------------------------------- capa 2: guardas ORM


def test_audit_event_save_existing_raises(examiner_user):
    """`save()` sobre pk existente -> NotImplementedError SIN tocar la BD."""
    evento = record_audit_event(
        action="LOGIN",
        resource_type="user",
        resource_id=str(examiner_user.pk),
        actor=examiner_user,
    )
    evento.action = "MANIPULADO"
    with pytest.raises(NotImplementedError, match="append-only"):
        evento.save()
    evento.refresh_from_db()
    assert evento.action == "LOGIN"


def test_audit_event_instance_delete_raises(examiner_user):
    """`delete()` de instancia -> NotImplementedError siempre (antes de la BD)."""
    evento = record_audit_event(
        action="LOGIN",
        resource_type="user",
        resource_id=str(examiner_user.pk),
        actor=examiner_user,
    )
    with pytest.raises(NotImplementedError, match="append-only"):
        evento.delete()
    assert AuditEvent.objects.filter(pk=evento.pk).exists()


# ------------------------------------------------ capas 3-4: BD (PG real only)


@pytest.mark.postgres_only
def test_audit_event_update_raises(examiner_user):
    """UPDATE por queryset -> DatabaseError del trigger `audit_event_no_update`."""
    evento = record_audit_event(
        action="LOGIN",
        resource_type="user",
        resource_id="1",
        actor=examiner_user,
    )
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        AuditEvent.objects.filter(pk=evento.pk).update(target="MANIPULADO")


@pytest.mark.postgres_only
def test_audit_event_delete_raises(examiner_user):
    """DELETE por queryset -> DatabaseError del trigger `audit_event_no_delete`."""
    evento = record_audit_event(
        action="LOGIN",
        resource_type="user",
        resource_id="2",
        actor=examiner_user,
    )
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        AuditEvent.objects.filter(pk=evento.pk).delete()


@pytest.mark.postgres_only
def test_triggers_exist(examiner_user):
    """`information_schema.triggers`: ambos triggers sobre la tabla audit."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="3")
    table = AuditEvent._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT trigger_name FROM information_schema.triggers " "WHERE event_object_table = %s",
            [table],
        )
        present = {row[0] for row in cursor.fetchall()}
    assert NO_UPDATE_TRIGGER in present
    assert NO_DELETE_TRIGGER in present


@pytest.mark.postgres_only
def test_verify_audit_chain_detects_missing_trigger(capsys):
    """Trigger dropeado en runtime -> exit 2 (indica manipulación del schema)."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="4")
    table = AuditEvent._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(f"DROP TRIGGER IF EXISTS {NO_UPDATE_TRIGGER} ON {table}")
    with pytest.raises(SystemExit) as excinfo:
        call_command("verify_audit_chain")
    assert excinfo.value.code == 2
    assert NO_UPDATE_TRIGGER in capsys.readouterr().out


@pytest.mark.postgres_only
def test_command_ok_on_postgres_reports_triggers(capsys):
    """Happy path en PostgreSQL: TRIGGERS activos + CADENA VÁLIDA, exit 0."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="5")
    call_command("verify_audit_chain")
    out = capsys.readouterr().out
    assert "TRIGGERS" in out
    assert "CADENA VÁLIDA" in out
