"""Comando `verify_audit_chain`: integridad de la auditoría (hallazgo 3).

Verifica DOS capas, en este orden (la manipulación del esquema es más grave
que una cadena rota: sin triggers append-only, un atacante podría DELETE +
recomputar la cadena):

1. Triggers append-only de PostgreSQL (`information_schema.triggers`).
   Ausentes -> exit 2 (indica manipulación del schema o migración
   `0002_audit_append_only` sin aplicar). En SQLite (suite de pruebas) se
   omite con un warning explícito.
2. Cadena SHA-256 completa (`apps.audit.services.verify_chain`); reporta el
   primer evento alterado.

Códigos de salida: 0 OK · 1 cadena rota · 2 triggers ausentes.
(Útil para cron de integridad: alertar en cualquier exit != 0.)
"""

from django.core.management.base import BaseCommand

from apps.audit.models import AuditEvent
from apps.audit.services import missing_audit_triggers, verify_chain


class Command(BaseCommand):
    """python manage.py verify_audit_chain

    Recalcula la cadena SHA-256 completa y verifica la existencia de los
    triggers append-only. Útil como cron diario de integridad.
    """

    help = (
        "Verifica la inmutabilidad de la auditoría: triggers append-only "
        "(PostgreSQL) y cadena de hash SHA-256 (exit 1 cadena rota, exit 2 "
        "triggers ausentes)."
    )

    def handle(self, *args, **options) -> None:  # type: ignore[no-untyped-def]
        table = AuditEvent._meta.db_table

        # ---- Capa 3: triggers append-only (PostgreSQL only) ---------------
        missing = missing_audit_triggers()
        if missing is None:
            self.stdout.write(
                self.style.WARNING(
                    "TRIGGERS: verificación omitida (vendor sin PostgreSQL; "
                    "la suite de pruebas corre sobre SQLite)."
                )
            )
        elif missing:
            self.stdout.write(
                self.style.ERROR(
                    f"TRIGGERS AUSENTES en '{table}': {', '.join(missing)}. "
                    "El esquema fue manipulado o la migración "
                    "0002_audit_append_only no está aplicada: la tabla de "
                    "auditoría ya NO es append-only a nivel de BD."
                )
            )
            raise SystemExit(2)
        else:
            self.stdout.write(
                self.style.SUCCESS("TRIGGERS: append-only activo (UPDATE/DELETE bloqueados en BD).")
            )

        # ---- Capa 1: cadena de hash SHA-256 -------------------------------
        valid, total, first_broken = verify_chain()
        if valid:
            self.stdout.write(self.style.SUCCESS(f"CADENA VÁLIDA: {total} eventos verificados."))
            return
        self.stdout.write(
            self.style.ERROR(
                f"CADENA INVÁLIDA: alteración detectada en el evento pk={first_broken} "
                f"(de {total} eventos)."
            )
        )
        raise SystemExit(1)
