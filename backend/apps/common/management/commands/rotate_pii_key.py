"""Management command: rotación segura de la clave PII (hallazgo 5).

Uso::

    python manage.py rotate_pii_key --new-key <b64-de-32-bytes> \
        [--dry-run] [--batch-size 500]

Semántica (procedimiento operativo completo: docs/DEPLOYMENT.md §4.4):

a. Valida `--new-key`: base64 de exactamente 32 bytes, distinta de las claves
   CURRENT/PREVIOUS vigentes (rotación sin efecto = error).
b. En MEMORIA (override_settings, proceso local): PREVIOUS := CURRENT,
   CURRENT := nueva, versión := N+1. El .env NO se toca: el operador lo
   persiste y reinicia servicios al final (paso manual documentado).
c. Descubre dinámicamente TODAS las columnas AESGCMEncryptedField
   (introspección de modelos; hoy: `exams_applicant.tax_id`,
   `exams_representative.document_id`) y las re-cifra por lotes con
   `transaction.atomic()` POR BATCH (keyset pagination por pk).
d. Por fila: lee el valor CRUDO por SQL directo y descifra ESTRICTO
   (`crypto.decrypt_pii` según el prefijo: vN-1 vía PREVIOUS) y re-cifra con
   la clave nueva (prefijo vN+1). Lectura y escritura van por `cursor()`
   parametrizado y portable: los ORM (`values_list`/`update()`) aplican los
   conversores del campo (`from_db_value` desde Django 2.0 y
   `get_prep_value`), que descifrarían/doblemente-cifrarían.
e. Si una fila falla (InvalidTag, clave ausente, ...), el batch se revierte
   y el comando aborta con exit 1 (CommandError). Es RE-EJECUTABLE: las filas
   ya rotadas (vN+1) descifran con la nueva CURRENT.
f. Al terminar: resumen (filas por columna, tiempo, versión nueva) + evento
   de auditoría `PII_KEY_ROTATED` + recordatorio de la acción manual del
   operador. `--dry-run` valida la clave y cuenta filas por generación SIN
   escribir.
"""

import time
from collections import Counter
from uuid import UUID

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, models, transaction
from django.test.utils import override_settings

from apps.audit.services import AuditAction, record_audit_event
from apps.common import crypto
from apps.common.fields import AESGCMEncryptedField

# Generación de una fila según el prefijo crudo (para el desglose del resumen).
_LEGACY = "legacy (sin prefijo)"
_Pk = str | int | UUID


def _data_version(raw: str) -> str:
    """Etiqueta de generación de un valor crudo: 'v1', 'v2', ... o legacy."""
    if crypto.has_version_prefix(raw):
        return raw.split(":", 1)[0]
    return _LEGACY


def _column_triplet(model: type[models.Model], field_name: str) -> tuple[str, str, str]:
    """(tabla, columna, columna_pk) con estrechamiento de tipos explícito."""
    field = model._meta.get_field(field_name)
    if not isinstance(field, models.Field):
        raise CommandError(f"{model.__name__}.{field_name} no es un campo de columna.")
    return model._meta.db_table, field.column, model._meta.pk.column


class Command(BaseCommand):
    """python manage.py rotate_pii_key — re-cifra la PII con una clave nueva."""

    help = (
        "Rota la clave AES-256-GCM de PII re-cifrando todas las columnas "
        "cifradas (keyring multi-versión, hallazgo 5). No modifica .env."
    )

    def add_arguments(self, parser) -> None:  # type: ignore[no-untyped-def]
        parser.add_argument(
            "--new-key",
            required=True,
            help="Clave nueva: base64 (urlsafe o estándar) de exactamente 32 bytes.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Valida la clave y cuenta filas por generación; no escribe.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="Filas por transacción (default 500).",
        )

    # ------------------------------------------------------------ descubrimiento

    @staticmethod
    def _targets() -> list[tuple[type[models.Model], str]]:
        """Columnas cifradas de todo el registro de apps, en orden estable."""
        targets: list[tuple[type[models.Model], str]] = []
        for model in apps.get_models():
            for field in model._meta.concrete_fields:
                if isinstance(field, AESGCMEncryptedField):
                    targets.append((model, field.name))
        return targets

    # ---------------------------------------------------------------- validación

    def _validate_new_key(self, new_key_raw: str) -> None:
        """(a) Clave nueva bien formada y distinta de CURRENT/PREVIOUS."""
        try:
            new_key = crypto.decode_key(new_key_raw, label="clave nueva")
            current_raw = crypto.current_key_raw()
            if not current_raw:
                raise crypto.PIIConfigurationError(
                    "No hay clave PII vigente configurada "
                    "(PII_ENCRYPTION_KEY_CURRENT / PII_ENCRYPTION_KEY)."
                )
            current_key = crypto.decode_key(current_raw, label="clave CURRENT")
        except crypto.PIIConfigurationError as exc:
            raise CommandError(str(exc)) from exc
        if new_key == current_key:
            raise CommandError("La clave nueva es idéntica a la CURRENT: rotación sin efecto.")
        previous_raw = crypto.previous_key_raw()
        if previous_raw and crypto.decode_key(previous_raw, label="clave PREVIOUS") == new_key:
            raise CommandError("La clave nueva es idéntica a la PREVIOUS.")

    # ------------------------------------------------------------- re-cifrado

    def _rotate_column(self, model: type[models.Model], field_name: str, batch_size: int) -> int:
        """Re-cifra una columna por batches atómicos (keyset pagination).

        Lectura y escritura por SQL directo: los conversores ORM
        (`from_db_value`/`get_prep_value`) distorsionarían el cifrado (el
        descifrado estricto y sin silencios exige el valor crudo de la BD).
        Devuelve el número de filas re-cifradas; un fallo de fila revierte el
        batch completo y propaga CommandError (exit 1).
        """
        table, column, pk_column = _column_triplet(model, field_name)
        processed = 0
        last_pk: _Pk | None = None
        while True:
            select_sql = (
                f"SELECT {pk_column}, {column} FROM {table}"
                + (f" WHERE {pk_column} > %s" if last_pk is not None else "")
                + f" ORDER BY {pk_column} LIMIT {int(batch_size)}"
            )
            with connection.cursor() as cursor:
                cursor.execute(select_sql, [] if last_pk is None else [last_pk])
                rows = cursor.fetchall()
            if not rows:
                break
            try:
                with transaction.atomic(), connection.cursor() as cursor:
                    for pk, raw in rows:
                        if not raw:
                            continue
                        plain = crypto.decrypt_pii(raw)  # estricto: vN-1 vía PREVIOUS
                        cursor.execute(
                            f"UPDATE {table} SET {column} = %s WHERE {pk_column} = %s",
                            [crypto.encrypt_pii(plain), pk],  # prefijo v(N+1)
                        )
                        processed += 1
                    last_pk = rows[-1][0]
            except Exception as exc:  # noqa: BLE001 - cualquier fallo revierte el batch
                raise CommandError(
                    f"Fallo re-cifrando {table}.{column} en el batch que sigue a "
                    f"pk={last_pk} (batch revertido, sin estado parcial): {exc!r}"
                ) from exc
            self.stdout.write(f"    {table}.{column}: {processed} filas re-cifradas")
        return processed

    # ------------------------------------------------------------------ handle

    def handle(self, *args, **options) -> None:  # type: ignore[no-untyped-def]
        new_key_raw: str = options["new_key"].strip()
        dry_run: bool = options["dry_run"]
        batch_size: int = options["batch_size"]
        if batch_size < 1:
            raise CommandError("--batch-size debe ser >= 1.")
        self._validate_new_key(new_key_raw)
        targets = self._targets()
        if not targets:
            raise CommandError("No se encontraron columnas AESGCMEncryptedField.")

        inventory = self._count_by_version(targets)
        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    "DRY-RUN: clave nueva válida (32 bytes) y distinta de CURRENT/PREVIOUS. "
                    "Sin escritura. Inventario por generación:"
                )
            )
            for (table, column), counter in inventory:
                detail = ", ".join(
                    f"{version}: {count} filas" for version, count in counter.items()
                )
                self.stdout.write(f"    {table}.{column} -> {detail or 'sin filas'}")
            return

        old_version = crypto.current_version()
        new_version = old_version + 1
        old_current_raw = crypto.current_key_raw()
        started = time.monotonic()
        self.stdout.write(f"Rotando PII: v{old_version} -> v{new_version} (batch={batch_size}).")

        # (b) keyring en memoria: PREVIOUS := CURRENT, CURRENT := nueva, N+1.
        with override_settings(
            PII_ENCRYPTION_KEY_CURRENT=new_key_raw,
            PII_ENCRYPTION_KEY_PREVIOUS=old_current_raw,
            PII_KEY_VERSION_CURRENT=new_version,
        ):
            totals: dict[str, int] = {}
            for model, field_name in targets:
                table, column, _ = _column_triplet(model, field_name)
                totals[f"{table}.{column}"] = self._rotate_column(model, field_name, batch_size)

        elapsed = time.monotonic() - started
        total_rows = sum(totals.values())
        self.stdout.write(
            self.style.SUCCESS(
                f"Rotación completada: {total_rows} filas re-cifradas a v{new_version} "
                f"en {elapsed:.1f}s. Detalle: {totals}."
            )
        )
        record_audit_event(
            action=AuditAction.PII_KEY_ROTATED,
            resource_type="system",
            resource_id=f"pii-key-v{new_version}",
            payload={
                "rows": total_rows,
                "newVersion": new_version,
                "elapsedSeconds": round(elapsed, 2),
            },
        )
        self.stdout.write(
            self.style.WARNING(
                "ACCIÓN MANUAL: actualice .env con PII_ENCRYPTION_KEY_CURRENT=<clave nueva>, "
                f"PII_ENCRYPTION_KEY_PREVIOUS=<clave anterior> y PII_KEY_VERSION_CURRENT={new_version}, "
                "y reinicie web/worker/beat (los servicios en ejecución aún usan el keyring "
                "anterior; los datos ya están en v" + str(new_version) + ")."
            )
        )

    # ---------------------------------------------------------------- inventario

    def _count_by_version(
        self, targets: list[tuple[type[models.Model], str]]
    ) -> list[tuple[tuple[str, str], Counter[str]]]:
        """Filas por (tabla, columna) agrupadas por generación (solo lecturas)."""
        inventory: list[tuple[tuple[str, str], Counter[str]]] = []
        for model, field_name in targets:
            table, column, _ = _column_triplet(model, field_name)
            counter: Counter[str] = Counter()
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL AND {column} <> ''"
                )
                for (value,) in cursor.fetchall():
                    counter[_data_version(value)] += 1
            inventory.append(((table, column), counter))
        return inventory
