"""Añade Exam.phonetic_key con backfill e índice.

Tres pasos deliberadamente separados:

1. Añadir la columna SIN índice (barato incluso con millones de filas).
2. Backfill de las filas existentes en batches de 1000 (no bloquea la tabla).
3. Crear el índice B-tree (rápido porque la columna ya tiene datos).

Si en el futuro la tabla crece a millones de filas y el `ALTER TABLE` del
paso 1 empieza a molestar, migrar el paso 3 a `AddIndexConcurrently` (solo
PostgreSQL, fuera de transacción):
    from django.contrib.postgres.operations import AddIndexConcurrently
"""

from django.db import migrations, models


def backfill_phonetic_key(apps, schema_editor):
    """Rellena ``Exam.phonetic_key`` para filas existentes, en batches de 1000.

    Importa ``phonetic_key`` DENTRO de la función porque las migraciones se
    ejecutan antes de que el registro de apps esté completamente inicializado;
    importar a nivel de módulo puede fallar en tests con `--keepdb`.
    """
    from apps.common.phonetics import phonetic_key

    Exam = apps.get_model("exams", "Exam")
    batch_size = 1000
    pending: list = []

    qs = Exam.objects.only("id", "trademark_name").iterator(chunk_size=batch_size)
    for exam in qs:
        pending.append(
            Exam(
                id=exam.id,
                phonetic_key=(
                    phonetic_key(exam.trademark_name) if exam.trademark_name else ""
                ),
            )
        )
        if len(pending) >= batch_size:
            Exam.objects.bulk_update(pending, ["phonetic_key"])
            pending = []
    if pending:
        Exam.objects.bulk_update(pending, ["phonetic_key"])


def reverse_backfill(apps, schema_editor):
    """Rollback: vacía la columna (el ALTER de abajo la elimina)."""
    Exam = apps.get_model("exams", "Exam")
    Exam.objects.update(phonetic_key="")


class Migration(migrations.Migration):

    dependencies = [
        ("exams", "0003_examdocument_alter_examstatusevent_options_and_more"),  # AJUSTAR
    ]

    operations = [
        # 1) Columna sin índice (barato)
        migrations.AddField(
            model_name="exam",
            name="phonetic_key",
            field=models.CharField(blank=True, default="", max_length=255),
            preserve_default=False,
        ),
        # 2) Backfill en batches
        migrations.RunPython(backfill_phonetic_key, reverse_backfill),
        # 3) Índice B-tree (ahora que la columna tiene datos)
        migrations.AlterField(
            model_name="exam",
            name="phonetic_key",
            field=models.CharField(blank=True, db_index=True, default="", max_length=255),
        ),
    ]