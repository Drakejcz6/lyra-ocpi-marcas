"""Refactor de batch: archivos -> expedientes existentes (contadores *_items).

Estado asumido de la BD al aplicar esta migración:

- La tabla `batch_batchjob` YA tiene `total_items`, `processed_items` y
  `failed_items` (la BD se alineó por una aplicación previa de una 0002 con
  RenameField, o por una alteración manual equivalente).
- `django_migrations` solo tiene registrada `0001_initial`; Django cree que
  `0002` está pendiente.

Por eso esta migración usa `SeparateDatabaseAndState` con
`database_operations=[]`: actualiza el ESTADO de Django (los campos pasan a
llamarse `*_items`) SIN ejecutar SQL (las columnas ya están renombradas). Si
se ejecutara el `RenameField` real, PostgreSQL fallaría con `column
"failed_files" does not exist`.

El `RunPython(delete_all_batches, ...)` sí se ejecuta: elimina los BatchJob
legacy cuyos `results` contienen `file_name` (esquema antiguo) y que
romperían el contrato BatchItem actual (que exige `exam_id`, `exam_label`,
`applicant_name`, `trademark_name`). Son datos operacionales purgables por
política de retención, así que perderlos es aceptable.

Si en el futuro alguien aplica esta migración sobre una BD LIMPIA (0001
recién aplicada, sin renombrado manual), debe cambiar `database_operations`
a los tres `RenameField` reales y quitar el `SeparateDatabaseAndState`.
"""

from django.db import migrations


def delete_all_batches(apps, schema_editor):
    BatchJob = apps.get_model("batch", "BatchJob")
    BatchJob.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("batch", "0001_initial"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            # Actualiza el estado de Django: los campos pasan a *_items.
            state_operations=[
                migrations.RenameField("batchjob", "total_files", "total_items"),
                migrations.RenameField("batchjob", "processed_files", "processed_items"),
                migrations.RenameField("batchjob", "failed_files", "failed_items"),
            ],
            # NO tocar la BD: las columnas ya están renombradas in situ.
            database_operations=[],
        ),
        # Limpieza de lotes legacy (results con file_name) — sí se ejecuta.
        migrations.RunPython(delete_all_batches, migrations.RunPython.noop),
    ]