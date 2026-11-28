"""Carga la clasificación de Niza (JSON) en NiceClass + NiceTerm.

Uso:
    python manage.py load_niza_classification data/niza_clasificacion.json
    python manage.py load_niza_classification data/niza_clasificacion.json --fresh
    python manage.py load_niza_classification data/niza_clasificacion.json --edition-year 2025

Idempotente sin --fresh: re-ejecutar no duplica (usa ignore_conflicts).
Con --fresh: BORRA la edición entera y recarga desde cero.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.niza.models import NiceClass, NiceEdition, NiceTerm
from apps.niza.normalization import extract_variants, normalize_term


class Command(BaseCommand):
    help = "Carga la clasificación de Niza desde JSON a NiceClass/NiceTerm."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "json_path",
            type=str,
            help="Ruta al JSON {'1': [term, ...], ..., '45': [...]}.",
        )
        parser.add_argument(
            "--edition-year",
            type=int,
            default=2025,
            help="Año de la edición de Niza (default 2025).",
        )
        parser.add_argument(
            "--fresh",
            action="store_true",
            help="Borra la edición antes de cargar (DROP de NiceClass/NiceTerm).",
        )

    def handle(self, *args, **options) -> None:
        path = Path(options["json_path"])
        if not path.exists():
            raise CommandError(f"No existe el archivo: {path}")

        edition_year = options["edition_year"]
        fresh = options["fresh"]

        try:
            with path.open(encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            raise CommandError(f"JSON inválido: {exc}") from exc

        if not isinstance(data, dict) or not data:
            raise CommandError("El JSON debe ser un objeto {clase: [términos]}.")

        self.stdout.write(f"Cargando clasificación Niza {edition_year} desde {path}…")

        with transaction.atomic():
            edition, _ = NiceEdition.objects.get_or_create(
                year=edition_year,
                defaults={
                    "effective_from": date(edition_year, 1, 1),
                    "is_current": True,
                },
            )

            if fresh:
                deleted, _ = NiceClass.objects.filter(edition=edition).delete()
                self.stdout.write(f"  🗑️  Borradas {deleted} filas previas (--fresh).")

            total_classes = 0
            total_terms = 0
            total_variants = 0

            for class_key, terms_list in data.items():
                try:
                    class_number = int(class_key)
                except (TypeError, ValueError):
                    self.stdout.write(
                        self.style.WARNING(f"  ⚠️  Clave inválida ignorada: {class_key!r}")
                    )
                    continue

                if not (1 <= class_number <= 45):
                    self.stdout.write(
                        self.style.WARNING(f"  ⚠️  Clase fuera de rango 1–45: {class_number}")
                    )
                    continue

                nice_class, _ = NiceClass.objects.get_or_create(
                    edition=edition,
                    number=class_number,
                )
                total_classes += 1

                if not isinstance(terms_list, list):
                    self.stdout.write(
                        self.style.WARNING(
                            f"  ⚠️  Clase {class_number}: valor no es lista, ignorada."
                        )
                    )
                    continue

                to_create: list[NiceTerm] = []
                seen_normalized: set[str] = set()

                for raw_term in terms_list:
                    if not isinstance(raw_term, str) or not raw_term.strip():
                        continue
                    total_terms += 1
                    variants = extract_variants(raw_term)
                    for variant in variants:
                        normalized = normalize_term(variant)
                        if not normalized or normalized in seen_normalized:
                            continue
                        seen_normalized.add(normalized)
                        to_create.append(
                            NiceTerm(
                                edition=edition,
                                nice_class=nice_class,
                                term_raw=raw_term,
                                term_normalized=normalized,
                            )
                        )
                        total_variants += 1

                if to_create:
                    NiceTerm.objects.bulk_create(
                        to_create,
                        batch_size=500,
                        ignore_conflicts=True,
                    )

                self.stdout.write(
                    f"  Clase {class_number:>2}: "
                    f"{len(terms_list):>4} términos crudos → "
                    f"{len(to_create):>5} variantes"
                )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"✅ Carga completada:\n"
                f"   - {total_classes} clases\n"
                f"   - {total_terms} términos crudos\n"
                f"   - {total_variants} variantes insertadas\n"
                f"   - edición: Niza {edition_year}"
            )
        )
