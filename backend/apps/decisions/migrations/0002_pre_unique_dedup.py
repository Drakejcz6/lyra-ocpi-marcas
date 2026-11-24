"""Deduplica Decisiones históricas antes de aplicar unique_decision_per_exam.

El bug de lost updates (dos examinadores deciden a la vez -> gana el último)
dejó en bases de datos de desarrollo exámenes con más de una Decision. Esta
migración conserva la decisión MÁS RECIENTE por examen (la que refleja el
estado actual del expediente) y elimina las anteriores. Solo debe existir
contenido eliminable en entornos donde el bug estuvo activo; en una base
productiva limpia es un no-op.
"""

from django.db import migrations
from django.db.models import Count


def dedup_decisions(apps, schema_editor) -> None:
    """Conserva la última decisión por examen y elimina las anteriores."""
    Decision = apps.get_model("decisions", "Decision")
    duplicates = (
        Decision.objects.values("exam")
        .annotate(total=Count("id"))
        .filter(total__gt=1)
    )
    for row in duplicates:
        keep = (
            Decision.objects.filter(exam_id=row["exam"])
            .order_by("-timestamp", "-id")
            .values_list("id", flat=True)[0]
        )
        Decision.objects.filter(exam_id=row["exam"]).exclude(pk=keep).delete()


def restore_noop(apps, schema_editor) -> None:
    """Irreversible: las filas eliminadas eran artefactos del bug (sin recover)."""


class Migration(migrations.Migration):

    dependencies = [
        ("decisions", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(dedup_decisions, restore_noop),
    ]
