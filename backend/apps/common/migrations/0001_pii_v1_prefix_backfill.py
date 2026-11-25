"""Backfill idempotente: antepone `v1:` a los valores PII legacy sin prefijo.

Hallazgo 5 — normaliza el estado de los datos cifrados ANTES de la
introducción del keyring multi-versión, para que la rotación
(`rotate_pii_key`) y la verificación operativa puedan contar filas por
generación de clave.

- Idempotente: los valores con prefijo `vK:` se saltan (el `:` no aparece en
  base64, así que el patrón es inequívoco; ver `crypto.has_version_prefix`).
- Escribe por SQL directo (cursor + executemany parametrizado): un
  `QuerySet.update()` aplicaría `get_prep_value` del campo y CIFRARÍA DE
  NUEVO el valor ya cifrado (doble cifrado). Portable SQLite/PostgreSQL
  (hallazgo 4).
- Ejecuta por lotes implícitos dentro de la transacción atómica de la
  migración; los volúmenes de PII (solicitantes/apoderados) son acotados.
- Reversible: la operación inversa retira SOLO el prefijo `v1:`; los prefijos
  `vK:` con K != 1 se consideran datos ya rotados y NO se tocan.

Supuesto declarado: las únicas columnas AESGCMEncryptedField del proyecto son
`exams_applicant.tax_id` y `exams_representative.document_id` (verificado por
introspección; el comando de rotación descubre las columnas dinámicamente,
esta migración las fija para ejecutarse una sola vez).
"""

from django.db import migrations

from apps.common.crypto import has_version_prefix

TARGETS: tuple[tuple[str, str, str], ...] = (
    # (app_label, model, campo) — históricos de migración
    ("exams", "Applicant", "tax_id"),
    ("exams", "Representative", "document_id"),
)


def _iter_columns(apps, schema_editor):  # type: ignore[no-untyped-def]
    """(table, column, pk_column) por cada objetivo, desde el registro histórico."""
    for app_label, model_name, field_name in TARGETS:
        model = apps.get_model(app_label, model_name)
        field = model._meta.get_field(field_name)
        yield model._meta.db_table, field.column, model._meta.pk.column


def prefix_v1(apps, schema_editor) -> None:  # type: ignore[no-untyped-def]
    """Forward: `valor` -> `v1:valor` SOLO para filas sin prefijo."""
    from django.db import connection

    with connection.cursor() as cursor:
        for table, column, pk_column in _iter_columns(apps, schema_editor):
            cursor.execute(
                f"SELECT {pk_column}, {column} FROM {table} "
                f"WHERE {column} IS NOT NULL AND {column} <> ''"
            )
            updates = [
                (f"v1:{value}", pk)
                for pk, value in cursor.fetchall()
                if not has_version_prefix(value)
            ]
            cursor.executemany(f"UPDATE {table} SET {column} = %s WHERE {pk_column} = %s", updates)


def unprefix_v1(apps, schema_editor) -> None:  # type: ignore[no-untyped-def]
    """Reverse: retira SOLO el prefijo `v1:` (datos vK, K != 1, intactos)."""
    from django.db import connection

    with connection.cursor() as cursor:
        for table, column, pk_column in _iter_columns(apps, schema_editor):
            cursor.execute(
                f"SELECT {pk_column}, {column} FROM {table} " f"WHERE {column} LIKE 'v1:%'"
            )
            updates = [(value[len("v1:") :], pk) for pk, value in cursor.fetchall()]
            cursor.executemany(f"UPDATE {table} SET {column} = %s WHERE {pk_column} = %s", updates)


class Migration(migrations.Migration):

    dependencies = [
        ("exams", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(prefix_v1, unprefix_v1),
    ]
