"""Hallazgo 3: `audit_auditevent` append-only a nivel de base de datos.

DDL forward emitido contra PostgreSQL (el especificado por el hallazgo)::

    CREATE OR REPLACE FUNCTION prevent_audit_modification() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'audit_event is append-only (operation: %)', TG_OP; END;
    $$ LANGUAGE plpgsql;
    CREATE OR REPLACE TRIGGER audit_event_no_update BEFORE UPDATE ON audit_auditevent
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_modification();
    CREATE OR REPLACE TRIGGER audit_event_no_delete BEFORE DELETE ON audit_auditevent
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_modification();

Reversible: la operación inversa (RunPython) dropea triggers y función.

Supuestos declarados:

- La tabla real del modelo `AuditEvent` (app `audit`, sin `db_table` en
  `0001_initial`) es `audit_auditevent`; el DDL toma el nombre desde
  `_meta.db_table` en lugar de un literal, y los nombres de triggers/función
  se comparten con el comando `verify_audit_chain` vía `apps.audit.constants`.
- Se usa `RunPython` con vendor guard en lugar de `RunSQL` plano porque la
  suite de pruebas corre sobre SQLite en memoria
  (`config/settings/test.py`), donde este DDL plpgsql no aplica: allí la
  migración es un no-op. El SQL contra PostgreSQL es exactamente el del
  hallazgo. `CREATE OR REPLACE TRIGGER` requiere PostgreSQL >= 14 (prod: 16).
- `actor` pasa de `SET_NULL` a `PROTECT` (ver docstring del modelo): con el
  trigger activo, un borrado físico de usuario dispararía `SET NULL` (un
  UPDATE sobre audit) y moriría con el error críptico del trigger; `PROTECT`
  lo impide a nivel ORM con el error correcto.
"""

from django.conf import settings
from django.db import migrations, models

from apps.audit.constants import (
    APPEND_ONLY_FUNCTION,
    NO_DELETE_TRIGGER,
    NO_UPDATE_TRIGGER,
)

FORWARD_FUNCTION_SQL = """CREATE OR REPLACE FUNCTION {function}() RETURNS trigger AS $$
    BEGIN RAISE EXCEPTION 'audit_event is append-only (operation: %)', TG_OP; END;
$$ LANGUAGE plpgsql;"""

FORWARD_TRIGGER_SQL = """CREATE OR REPLACE TRIGGER {trigger}
    BEFORE {operation} ON {table}
    FOR EACH ROW EXECUTE FUNCTION {function}();"""

REVERSE_TRIGGER_SQL = "DROP TRIGGER IF EXISTS {trigger} ON {table};"
REVERSE_FUNCTION_SQL = "DROP FUNCTION IF EXISTS {function}();"


def _is_postgres(schema_editor) -> bool:  # type: ignore[no-untyped-def]
    """Guard por vendor: la suite corre en SQLite (ver docstring)."""
    return schema_editor.connection.vendor == "postgresql"


def _audit_table(apps) -> str:  # type: ignore[no-untyped-def]
    """Nombre físico de la tabla desde el registro histórico de migraciones."""
    return apps.get_model("audit", "AuditEvent")._meta.db_table


def create_triggers(apps, schema_editor) -> None:  # type: ignore[no-untyped-def]
    """Forward: función + triggers append-only (no-op fuera de PostgreSQL)."""
    if not _is_postgres(schema_editor):
        return
    table = _audit_table(apps)
    statements = [
        FORWARD_FUNCTION_SQL.format(function=APPEND_ONLY_FUNCTION),
        FORWARD_TRIGGER_SQL.format(
            trigger=NO_UPDATE_TRIGGER, operation="UPDATE", table=table, function=APPEND_ONLY_FUNCTION
        ),
        FORWARD_TRIGGER_SQL.format(
            trigger=NO_DELETE_TRIGGER, operation="DELETE", table=table, function=APPEND_ONLY_FUNCTION
        ),
    ]
    with schema_editor.connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)


def drop_triggers(apps, schema_editor) -> None:  # type: ignore[no-untyped-def]
    """Reverse: dropea triggers y función (no-op fuera de PostgreSQL)."""
    if not _is_postgres(schema_editor):
        return
    table = _audit_table(apps)
    statements = [
        REVERSE_TRIGGER_SQL.format(trigger=NO_UPDATE_TRIGGER, table=table),
        REVERSE_TRIGGER_SQL.format(trigger=NO_DELETE_TRIGGER, table=table),
        REVERSE_FUNCTION_SQL.format(function=APPEND_ONLY_FUNCTION),
    ]
    with schema_editor.connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)


class Migration(migrations.Migration):

    dependencies = [
        ("audit", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name='auditevent',
            name='actor',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.PROTECT,
                related_name='audit_events',
                to=settings.AUTH_USER_MODEL,
                verbose_name='actor',
            ),
        ),
        migrations.RunPython(create_triggers, drop_triggers),
    ]
