"""Pruebas de la política append-only de auditoría (hallazgo 3).

Desde el hallazgo 4 la suite corre POR DEFECTO sobre PostgreSQL 16 real
(decisión y evidencia: docs/APPS_AUDIT_DB_COMPAT.md), así que las pruebas de
DDL/BD (`@pytest.mark.postgres_only`) se ejecutan SIEMPRE en la corrida
autoritativa. El carril SQLite explícito (OCPI_TEST_SQLITE=1) las salta vía
hook en `conftest.py`: allí los triggers plpgsql no aplican. Las guardas ORM
(`save`/`delete` del modelo) son vendor-agnósticas y corren en ambos carriles.

Nota resuelta por el hallazgo 4: los tests de manipulación de
`test_audit_chain.py` simulan al atacante con `session_replication_role =
replica` (solo superusuario) para saltarse la capa 3 y validar la capa 1
(hash chain) sobre PostgreSQL real, que es el vendor de la suite por defecto.
"""

import pytest
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction

from apps.accounts.models import User
from apps.audit.constants import NO_DELETE_TRIGGER, NO_UPDATE_TRIGGER
from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event

pytestmark = pytest.mark.django_db


# ------------------------------------------------------- capa 2: guardas ORM


def test_audit_event_save_existing_raises(examiner_user: User) -> None:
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


def test_audit_event_instance_delete_raises(examiner_user: User) -> None:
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
def test_audit_event_update_raises(examiner_user: User) -> None:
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
def test_audit_event_delete_raises(examiner_user: User) -> None:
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
def test_triggers_exist(examiner_user: User) -> None:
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
def test_verify_audit_chain_detects_missing_trigger(capsys: pytest.CaptureFixture[str]) -> None:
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
def test_command_ok_on_postgres_reports_triggers(capsys: pytest.CaptureFixture[str]) -> None:
    """Happy path en PostgreSQL: TRIGGERS activos + CADENA VÁLIDA, exit 0."""
    record_audit_event(action="LOGIN", resource_type="user", resource_id="5")
    call_command("verify_audit_chain")
    out = capsys.readouterr().out
    assert "TRIGGERS" in out
    assert "CADENA VÁLIDA" in out
