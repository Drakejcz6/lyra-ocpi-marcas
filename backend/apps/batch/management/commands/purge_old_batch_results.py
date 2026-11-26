"""Comando de retención de resultados de lotes (hallazgo P2.5): SEGURO POR DEFECTO.

Sin argumentos solo informa (dry-run). La ejecución real exige --no-dry-run
y es exactamente la política que corre la tarea semanal de beat
(`apps.batch.tasks.purge_batch_results`). Solo elimina registros BatchJob;
los Exámenes creados por los lotes y AuditEvent nunca se tocan.
"""

import argparse
import json
from dataclasses import asdict

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.batch.services import purge_old_batch_results


class Command(BaseCommand):
    help = (
        "Elimina BatchJob fuera de la ventana RETENTION_BATCH_RESULTS_DAYS "
        "(default 90 días). Solo borra el registro operacional del lote; los "
        "Exámenes creados por el lote y AuditEvent (append-only) NUNCA se "
        "tocan. Seguro por defecto: sin --no-dry-run solo informa."
    )

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--dry-run",
            action=argparse.BooleanOptionalAction,
            default=True,
            help="Solo informa (default). Use --no-dry-run para ejecutar la purga.",
        )

    def handle(self, *args: str, **options: object) -> None:
        dry_run = bool(options.get("dry_run", True))
        if getattr(settings, "RETENTION_AUDIT_EVENT_DAYS", None) is not None:
            self.stdout.write(
                self.style.WARNING(
                    "RETENTION_AUDIT_EVENT_DAYS está configurado, pero AuditEvent "
                    "es append-only: NUNCA se borra ni se modifica (se ignora la "
                    "ventana configurada)."
                )
            )
        report = purge_old_batch_results(dry_run=dry_run)
        self.stdout.write(
            self.style.SUCCESS(json.dumps(asdict(report), default=str, ensure_ascii=False))
        )
