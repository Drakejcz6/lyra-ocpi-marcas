"""Comando `seed_demo`: siembra idempotente de usuarios demo para la intranet OCPI.

Ejecuta: python manage.py seed_demo [--force]

Responsabilidades (deliberadamente acotadas):

- **Usuarios demo por rol**: examinador, supervisor y admin. Son prerequisito
  para cualquier login de demostración y no dependen de datos de negocio.

NO siembra (a propósito):

- **Catálogo de Niza** (`NiceClass`/`NiceTerm`): se carga con
  `load_niza_classification <json>` desde el archivo oficial de la edición.
  Sembrarlo aquí duplicaría la fuente de verdad y arriesgaría inconsistencias.
- **Versiones del modelo de IA** (`ModelVersion`): son estado *real* del motor
  (métricas, `trained_at`, `status`, `rollback_reason`). Sembrarlas falsea el
  histórico y rompe la trazabilidad. Se gestionan por su ciclo de vida real
  (entrenamiento, promoción, rollback).
- Exámenes, corpus de marcas, dictámenes, decisiones, feedback ni lotes: los
  exámenes reales se importan con `import_real_exams` desde SQL Server OCPI.

Idempotencia:

- Sin `--force`: solo crea lo que falta. Nunca sobrescribe usuarios existentes
  (podrían tener contraseñas cambiadas legítimamente por su dueño).
- Con `--force`: restablece contraseña/rol/estado/email de los usuarios demo al
  estado canónico del comando. **No borra filas** para no chocar con FKs de
  auditoría, feedback o asignaciones (evita `ProtectedError`).

Al finalizar imprime un **diagnóstico del entorno** (usuarios, edición Niza
activa, versión del modelo activa) para detectar dependencias faltantes antes
de ejecutar `import_real_exams`.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User

PASSWORDS = {
    "examinador1": "OcpiExamen#2025",
    "supervisor1": "OcpiSupervisor#2025",
    "admin1": "OcpiAdmin#2025",
}

ROLES = {
    "examinador1": Role.EXAMINER,
    "supervisor1": Role.SUPERVISOR,
    "admin1": Role.ADMIN,
}

FULL_NAMES = {
    "examinador1": ("Yusmila", "Rodríguez"),
    "supervisor1": ("Ernesto", "Pérez"),
    "admin1": ("Marta", "González"),
}


class Command(BaseCommand):
    """Siembra idempotente de usuarios demo por rol (ver módulo)."""

    help = "Siembra idempotente de usuarios demo por rol."

    def add_arguments(self, parser) -> None:  # type: ignore[no-untyped-def]
        parser.add_argument(
            "--force",
            action="store_true",
            help=(
                "Restablece contraseñas/roles/estado/email de los usuarios demo "
                "al estado canónico del comando. No borra filas."
            ),
        )

    # ------------------------------------------------------------- usuarios --
    def _sembrar_usuarios(self, force: bool) -> None:
        """Crea los usuarios demo; con `--force` los restablece al estado canónico."""
        for username, password in PASSWORDS.items():
            role = ROLES[username]
            first_name, last_name = FULL_NAMES[username]
            email = f"{username}@ocpi.cu"

            user, creado = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": email,
                    "role": role,
                    "first_name": first_name,
                    "last_name": last_name,
                    "is_active": True,
                },
            )
            if creado:
                # get_or_create persiste sin password: la fijamos aparte.
                user.set_password(password)
                user.save(update_fields=["password"])
                continue

            # Sin --force: respetar el estado actual (no pisar contraseñas cambiadas).
            if not force:
                continue

            campos: list[str] = []
            if user.role != role:
                user.role = role
                campos.append("role")
            if not user.is_active:
                user.is_active = True
                campos.append("is_active")
            if user.email != email:
                user.email = email
                campos.append("email")
            user.set_password(password)
            campos.append("password")
            user.save(update_fields=campos)

    # ------------------------------------------------------------ diagnóstico --
    def _diagnostico(self) -> None:
        """Reporta el estado del entorno demo sin modificar nada."""
        # Imports diferidos: si estas apps aún no existen en algún despliegue
        # mínimo, el comando sigue siendo ejecutable para sembrar usuarios.
        try:
            from apps.model_registry.models import ModelVersion, VersionStatus
        except Exception:  # noqa: BLE001
            ModelVersion = None  # type: ignore[assignment]
            VersionStatus = None  # type: ignore[assignment]

        try:
            from apps.niza.models import NiceEdition, NiceTerm
        except Exception:  # noqa: BLE001
            NiceEdition = None  # type: ignore[assignment]
            NiceTerm = None  # type: ignore[assignment]

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Estado del entorno"))

        # Usuarios
        for username in sorted(PASSWORDS):
            try:
                u = User.objects.get(username=username)
                estado = "activo" if u.is_active else "inactivo"
                self.stdout.write(f"  ✓ usuario {username:<14} rol={str(u.role):<10} {estado}")
            except User.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(f"  ✗ usuario {username} NO existe (¿corriste sin --force?)")
                )

        # Edición de Niza
        if NiceEdition is None or NiceTerm is None:
            self.stdout.write(
                self.style.WARNING(
                    "  ⚠️  App 'niza' no disponible: no se puede verificar el catálogo."
                )
            )
        else:
            edicion = NiceEdition.objects.filter(is_current=True).order_by("-year").first()
            if edicion is None:
                self.stdout.write(
                    self.style.WARNING(
                        "  ⚠️  Sin edición de Niza activa. Ejecuta: load_niza_classification <json>"
                    )
                )
            else:
                n_terms = NiceTerm.objects.filter(edition=edicion).count()
                self.stdout.write(f"  ✓ edición Niza {edicion.year} activa — {n_terms} términos")

        # Versión del modelo IA
        if ModelVersion is None or VersionStatus is None:
            self.stdout.write(
                self.style.WARNING(
                    "  ⚠️  App 'model_registry' no disponible: no se puede verificar el modelo."
                )
            )
        else:
            activo = ModelVersion.objects.filter(status=VersionStatus.ACTIVE).first()
            if activo is None:
                self.stdout.write(
                    self.style.WARNING(
                        "  ⚠️  Sin ModelVersion ACTIVE. El análisis de IA no podrá ejecutarse."
                    )
                )
            else:
                self.stdout.write(f"  ✓ modelo IA activo: {activo.version}")

    # --------------------------------------------------------------- resumen --
    def _resumen(self) -> None:
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=== seed_demo completado ==="))
        self.stdout.write(f"Usuarios demo: {', '.join(sorted(PASSWORDS))}")
        self.stdout.write(
            "Catálogo de Niza: gestionado por 'load_niza_classification' (no se siembra)."
        )
        self.stdout.write(
            "Versiones del modelo: gestionadas por 'model_registry' (no se siembran)."
        )
        self.stdout.write("Exámenes: gestionados por 'import_real_exams' desde SQL Server OCPI.")

    # ------------------------------------------------------------ principal --
    def handle(self, *args, **options) -> None:  # type: ignore[no-untyped-def]
        force: bool = options["force"]
        with transaction.atomic():
            self._sembrar_usuarios(force)
        self._resumen()
        self._diagnostico()
