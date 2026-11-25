"""Comando de retención de feedback (hallazgo P2.5): SEGURO POR DEFECTO.

Sin argumentos solo informa (dry-run). La ejecución real exige --no-dry-run
y es exactamente la política que corre la tarea semanal de beat
(`apps.feedback.tasks.purge_feedback_retention`), de modo que lo que un
operador prueba a mano es lo que ejecuta el scheduler.
"""

import argparse
import json
from dataclasses import asdict

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.feedback.services import purge_old_feedback


class Command(BaseCommand):
    help = (
        "Anonimiza Feedback con used_in_training=True fuera de la ventana "
        "RETENTION_FEEDBACK_DAYS (default 1825 días): justification -> "
        "\"[purged]\" + marca anonymized_at; NUNCA borra registros ni toca "
        "AuditEvent (append-only). Seguro por defecto: sin --no-dry-run solo "
        "informa."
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
        report = purge_old_feedback(dry_run=dry_run)
        self.stdout.write(
            self.style.SUCCESS(json.dumps(asdict(report), default=str, ensure_ascii=False))
        )
