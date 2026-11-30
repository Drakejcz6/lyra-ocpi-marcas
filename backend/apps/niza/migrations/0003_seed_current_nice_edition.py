"""Siembra la edición vigente de Niza (2025).

`apps/niza/services.save_niza_validation` exige que exista una
`NiceEdition.is_current=True` antes de persistir cualquier validación.
La migración `0002` solo crea las tablas `NiceClass`/`NiceTerm` y no
siembra la edición, así que sin esta `0003` el test DB queda vacío y
`run_analysis` falla con:

    RuntimeError: No hay edición de Niza vigente.

Idempotente y reversible: si ya existe una edición 2025, la reutiliza
(rellenando `effective_from` si estuviera a NULL, por si una versión
anterior de esta migración la dejó a medias); si hay otras con
`is_current=True`, las desmarca (el guard asume una única edición
corriente). El rollback NO borra filas (podrían estar referenciadas por
NizaValidation/NiceClass/NiceTerm); solo desmarca.

`effective_from` es `DateField` NOT NULL sin default en el modelo
(apps/niza/models.py), y las ediciones de Niza entran en vigor el 1 de
enero del año que les da nombre.
"""

from datetime import date

from django.db import migrations


NICE_EDITION_YEAR = 2025
NICE_EDITION_EFFECTIVE_FROM = date(2025, 1, 1)


def seed_current_nice_edition(apps, schema_editor):
    NiceEdition = apps.get_model("niza", "NiceEdition")

    edition, _ = NiceEdition.objects.get_or_create(
        year=NICE_EDITION_YEAR,
        defaults={
            "effective_from": NICE_EDITION_EFFECTIVE_FROM,
            "is_current": True,
        },
    )
    # Reparar filas creadas por versiones previas de esta migración que
    # dejaron effective_from a NULL (no debería ocurrir en una BD creada
    # desde cero, pero es barato y evita sorpresas con --reuse-db).
    if edition.effective_from is None:
        edition.effective_from = NICE_EDITION_EFFECTIVE_FROM
    # Garantizar que SOLO esta edición queda vigente.
    (
        NiceEdition.objects.exclude(pk=edition.pk)
        .filter(is_current=True)
        .update(is_current=False)
    )
    if not edition.is_current:
        edition.is_current = True
    edition.save(update_fields=["effective_from", "is_current"])


def unseed_current_nice_edition(apps, schema_editor):
    # Reversible sin borrar datos: solo desmarca la vigencia.
    NiceEdition = apps.get_model("niza", "NiceEdition")
    NiceEdition.objects.filter(year=NICE_EDITION_YEAR).update(is_current=False)


class Migration(migrations.Migration):
    dependencies = [
        (
            "niza",
            "0002_nizavalidationitem_exam_product_niceclass_niceterm_and_more",
        ),
    ]

    operations = [
        migrations.RunPython(
            seed_current_nice_edition,
            unseed_current_nice_edition,
        ),
    ]