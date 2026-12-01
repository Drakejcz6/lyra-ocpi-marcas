"""Carga el glosario de Niza a NizaGlossaryItem desde NiceTerm (edición vigente).

Uso:
    python manage.py load_niza_glossary
    python manage.py load_niza_glossary --fresh

Idempotente por defecto (get_or_create por niza_class+term).
Con --fresh: borra NizaGlossaryItem antes de cargar.

La fuente es NiceTerm (poblada por `load_niza_classification`), no el JSON.
Deduplica por (nice_class, term_raw) para no crear una ficha por cada
variante normalizada de un mismo término.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.glossary.models import NizaGlossaryItem
from apps.niza.models import NiceEdition, NiceTerm


class Command(BaseCommand):
    help = "Carga NizaGlossaryItem desde NiceTerm de la edición vigente."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--fresh",
            action="store_true",
            help="Borra NizaGlossaryItem antes de cargar.",
        )

    def handle(self, *args, **options) -> None:
        edition = NiceEdition.objects.filter(is_current=True).first()
        if edition is None:
            self.stderr.write(self.style.ERROR("Sin edición Niza vigente."))
            return

        rows = (
            NiceTerm.objects.filter(edition=edition)
            .values_list("term_raw", "nice_class__number")
            .distinct()
        )
        if not rows:
            self.stderr.write(self.style.ERROR("Sin términos en la edición vigente."))
            return

        with transaction.atomic():
            if options["fresh"]:
                deleted, _ = NizaGlossaryItem.objects.all().delete()
                self.stdout.write(f"  Borradas {deleted} filas previas (--fresh).")

            created = 0
            skipped = 0
            for term_raw, class_number in rows:
                if not term_raw or not term_raw.strip():
                    continue
                _, was_created = NizaGlossaryItem.objects.get_or_create(
                    niza_class=class_number,
                    term=term_raw,
                    defaults={"class_description": "", "synonyms": []},
                )
                created += int(was_created)
                skipped += int(not was_created)

        self.stdout.write(
            self.style.SUCCESS(
                f"✅ Glosario cargado (Niza {edition.year}): "
                f"{created} nuevos, {skipped} existentes."
            )
        )
