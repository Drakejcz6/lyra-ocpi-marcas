"""Hallazgo P2.11 — ciclo de vida del dictamen (migración aditiva).

- `DraftDictamen.is_frozen`: congelamiento del borrador tras una decisión
  terminal (ACCEPT/REJECT); un borrador congelado no admite PATCH ni
  regeneración (409 DRAFT_LOCKED). Default False: los borradores existentes
  de exámenes aún no decididos siguen editables (backfill en cascada
  innecesario: los exámenes ya decididos sin `is_frozen` quedan cubiertos
  por la guardia de estado del examen en `dictamen.services`).
- `DraftDictamenRevision` (nueva tabla): snapshot inmutable de cada versión
  del borrador (v1 IA, v2..vN humanas) con UNIQUE (exam, version) para un
  historial legal sin duplicados.
"""

import django.core.validators
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dictamen", "0001_initial"),
        ("exams", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="draftdictamen",
            name="is_frozen",
            field=models.BooleanField(
                db_index=True, default=False, editable=False, verbose_name="congelado"
            ),
        ),
        migrations.CreateModel(
            name="DraftDictamenRevision",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="creado")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="actualizado")),
                ("version", models.PositiveIntegerField(verbose_name="versión")),
                ("conclusion", models.TextField(verbose_name="conclusión")),
                (
                    "legal_basis",
                    models.JSONField(blank=True, default=list, verbose_name="fundamentación legal"),
                ),
                ("analysis", models.TextField(blank=True, default="", verbose_name="análisis")),
                (
                    "recommendation",
                    models.CharField(
                        choices=[
                            ("APPROVE", "Aprobar"),
                            ("REJECT", "Denegar"),
                            ("OBSERVE", "Observar"),
                        ],
                        default="OBSERVE",
                        max_length=16,
                        verbose_name="recomendación",
                    ),
                ),
                (
                    "confidence",
                    models.FloatField(
                        default=0,
                        validators=[
                            django.core.validators.MinValueValidator(0.0),
                            django.core.validators.MaxValueValidator(100.0),
                        ],
                        verbose_name="confianza",
                    ),
                ),
                (
                    "origin",
                    models.CharField(
                        choices=[("IA", "Generada por IA"), ("HUMANO", "Editada por humano")],
                        default="IA",
                        max_length=16,
                        verbose_name="origen",
                    ),
                ),
                (
                    "edited_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="dictamen_revisions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="editada por",
                    ),
                ),
                (
                    "exam",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="draft_revisions",
                        to="exams.exam",
                        verbose_name="examen",
                    ),
                ),
            ],
            options={
                "verbose_name": "revisión de dictamen",
                "verbose_name_plural": "revisiones de dictamen",
                "ordering": ["exam", "version"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("exam", "version"), name="unique_draft_revision_per_version"
                    )
                ],
            },
        ),
    ]
