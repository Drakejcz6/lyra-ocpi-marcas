"""Comando `verify_audit_chain`: verifica la integridad de la cadena de auditoría."""

from django.core.management.base import BaseCommand

from apps.audit.services import verify_chain


class Command(BaseCommand):
    """python manage.py verify_audit_chain

    Recalcula la cadena SHA-256 completa y reporta el primer evento alterado.
    Código de salida 1 si la cadena está rota (útil para cron de integridad).
    """

    help = "Verifica la inmutabilidad de la cadena de hash de auditoría."

    def handle(self, *args, **options) -> None:  # type: ignore[no-untyped-def]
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
