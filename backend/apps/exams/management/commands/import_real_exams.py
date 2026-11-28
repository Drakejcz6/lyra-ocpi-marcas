"""Importa N marcas reales de SQL Server (OCPI) a PostgreSQL para el análisis.

Uso:
    python manage.py import_real_exams --limit 10 --dry-run --verbose
    python manage.py import_real_exams --limit 10 --dry-run --sample
    python manage.py import_real_exams --limit 2000 --skip-logos

Los exámenes importados entran SIEMPRE con status=PENDING: el `status` de Exam
es el workflow interno de Lyra, no el estado real del expediente en OCPI (que
se guarda en `notes` para referencia del examinador).

Idempotente por `file_number`: re-ejecutar actualiza datos de negocio, no
duplica ni borra análisis previos.

Nota sobre `ExamProduct.term`: es CharField(max_length=255) en el modelo
actual, mientras que las descripciones de Niza llegan a 1500+ caracteres.
`_truncate_term()` corta en el último ';' bajo 255 para no dejar frases a
medias. Si se migra `term` a TextField, el helper sigue funcionando como
red de seguridad sin pérdida (devuelve el texto tal cual si len <= 255).

Nota sobre signos "vacíos": OCPI puede tener marcas cuya fila en `IP_LOGO`
existe pero `LOGO_DATA` es NULL/empty, y cuyo `TITLE` también es NULL/empty.
No son un error de importación: son registros reales sin elemento analizable.
Se importan como `FIGURATIVE` con nombre placeholder `FIGURATIVA (<exp>)`,
descripción explicativa y nota "Sin logo ni denominación en OCPI". El
examinador los verá en la bandeja y podrá revisarlos manualmente.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.exams.models import (
    Applicant,
    Exam,
    ExamProduct,
    ExamStatus,
    Representative,
    SignType,
)

logger = logging.getLogger(__name__)


SQL_TEMPLATE = """
SELECT TOP ({limit})
    (CAST(m.FILE_SEQ AS VARCHAR) + '/' +
     CAST(m.FILE_TYP AS VARCHAR) + '/' +
     CAST(m.FILE_SER AS VARCHAR) + '/' +
     CAST(m.FILE_NBR AS VARCHAR)) AS EXPEDIENTE,
    MAX(CAST(f.TITLE AS NVARCHAR(MAX))) AS MARCA,
    MAX(CAST(p1.PERSON_NAME AS NVARCHAR(MAX))) AS TITULAR,
    MAX(CAST(p2.PERSON_NAME AS NVARCHAR(MAX))) AS REPRESENTANTE,
    MAX(CAST(lg.LOGO_DATA AS VARBINARY(MAX))) AS LOGO,
    MAX(CAST(m.TRANSLATION AS NVARCHAR(MAX))) AS TRANSLATION,
    STUFF((
        SELECT ', ' + CAST(nc.NICE_CLASS_CODE AS VARCHAR)
        FROM CU.IP_MARK_NICE_CLASSES nc
        WHERE nc.FILE_SEQ = m.FILE_SEQ AND nc.FILE_TYP = m.FILE_TYP
          AND nc.FILE_SER = m.FILE_SER AND nc.FILE_NBR = m.FILE_NBR
        ORDER BY nc.NICE_CLASS_CODE
        FOR XML PATH('')
    ), 1, 2, '') AS CLASSES_LIST,
    STUFF((
        SELECT ' | ' + CAST(nc.NICE_CLASS_DESCRIPTION AS VARCHAR(MAX))
        FROM CU.IP_MARK_NICE_CLASSES nc
        WHERE nc.FILE_SEQ = m.FILE_SEQ AND nc.FILE_TYP = m.FILE_TYP
          AND nc.FILE_SER = m.FILE_SER AND nc.FILE_NBR = m.FILE_NBR
        ORDER BY nc.NICE_CLASS_CODE
        FOR XML PATH('')
    ), 1, 3, '') AS DESCRIPTIONS_LIST,
    MAX(CAST(st.DES_STATUS AS NVARCHAR(MAX))) AS ESTADO_DESC,
    MAX(CAST(st.COD_STATUS AS NVARCHAR(MAX))) AS ESTADO_COD,
    MAX(CAST(COALESCE(f.FILING_DATE, f.INT_FILING_DATE) AS DATE)) AS FECHA_PRESENTACION
FROM CU.IP_MARK m
LEFT JOIN CU.IP_FILE f  ON f.FILE_SEQ  = m.FILE_SEQ  AND f.FILE_TYP  = m.FILE_TYP  AND f.FILE_SER  = m.FILE_SER  AND f.FILE_NBR  = m.FILE_NBR
LEFT JOIN CU.IP_PERSON p1 ON p1.PERSON_NBR = m.MAIN_OWNER_PERSON_NBR
LEFT JOIN CU.IP_PERSON p2 ON p2.PERSON_NBR = m.SERVICE_PERSON_NBR
JOIN CU.IP_LOGO lg ON lg.FILE_SEQ = f.FILE_SEQ AND lg.FILE_TYP = f.FILE_TYP AND lg.FILE_SER = f.FILE_SER AND lg.FILE_NBR = f.FILE_NBR
JOIN CU.IP_MARK_NICE_CLASSES nc ON nc.FILE_SEQ = m.FILE_SEQ AND nc.FILE_TYP = m.FILE_TYP AND nc.FILE_SER = m.FILE_SER AND nc.FILE_NBR = m.FILE_NBR
JOIN CU.IP_PROC pr ON pr.FILE_SEQ = m.FILE_SEQ AND pr.FILE_TYP = m.FILE_TYP AND pr.FILE_SER = m.FILE_SER AND pr.FILE_NBR = m.FILE_NBR
JOIN CU.STATUS st ON st.COD_STATUS = pr.STATUS_CODE
WHERE (f.TITLE IS NULL OR f.TITLE NOT LIKE '%error%')
  AND st.COD_STATUS NOT IN (
    '039','040','041','044','095','097','105','108','111','146','179',
    '225','226','227','237','238','252','253','283','285','MADN','MADR'
  )
GROUP BY m.FILE_SEQ, m.FILE_TYP, m.FILE_SER, m.FILE_NBR
ORDER BY m.FILE_SEQ, m.FILE_TYP, m.FILE_SER, m.FILE_NBR DESC
"""


def _split_csv(value: str | None) -> list[str]:
    """Divide `'a, b, c'` en `['a', 'b', 'c']`."""
    return [c.strip() for c in (value or "").split(",") if c.strip()]


def _split_pipe(value: str | None) -> list[str]:
    """Divide `'a | b | c'` en `['a', 'b', 'c']`."""
    return [c.strip() for c in (value or "").split("|") if c.strip()]


def _truncate_term(text: str, max_len: int = 255) -> str:
    """Trunca de forma segura respetando Unicode y cortando en ';' si puede."""
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    cutoff = text.rfind(";", 0, max_len - 1)
    if cutoff > max_len // 2:
        return text[: cutoff + 1].rstrip()
    return text[: max_len - 1].rstrip() + "…"


class Command(BaseCommand):
    help = "Importa marcas reales de SQL Server (OCPI) a PostgreSQL para análisis."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--limit", type=int, default=2000)
        parser.add_argument(
            "--dry-run", action="store_true", help="Valida sin escribir en PostgreSQL."
        )
        parser.add_argument(
            "--skip-logos", action="store_true", help="No importa `sign_image` (más rápido)."
        )
        parser.add_argument("--batch-size", type=int, default=200)
        parser.add_argument(
            "--assign-to",
            type=str,
            default="",
            help="Username al que se asignan los exámenes importados.",
        )
        parser.add_argument(
            "--verbose", action="store_true", help="Muestra una línea por fila en tiempo real."
        )
        parser.add_argument(
            "--progress-every",
            type=int,
            default=0,
            help="Cada N filas imprime progreso (0 = solo por lote).",
        )
        parser.add_argument(
            "--show-sql", action="store_true", help="Imprime el SQL antes de ejecutarlo."
        )
        parser.add_argument(
            "--sample",
            action="store_true",
            help="Imprime el primer registro convertido y sale (no escribe).",
        )

    def _print(self, msg: str = "", style=None) -> None:
        """Write + flush (Windows-safe: evita el buffer de stdout en PowerShell)."""
        if style is not None:
            self.stdout.write(style(msg))
        else:
            self.stdout.write(msg)
        self.stdout.flush()
        sys.stdout.flush()

    def handle(self, *args, **options) -> None:
        limit = options["limit"]
        dry_run = options["dry_run"]
        skip_logos = options["skip_logos"]
        batch_size = options["batch_size"]
        assign_to_username = options["assign_to"]
        verbose = options["verbose"]
        progress_every = options["progress_every"]
        show_sql = options["show_sql"]
        sample = options["sample"]

        if show_sql:
            self._print("─── SQL a ejecutar ───", self.style.MIGRATE_HEADING)
            self._print(SQL_TEMPLATE.format(limit=limit))
            self._print("──────────────────────")

        assigned_to = None
        if assign_to_username:
            from apps.accounts.models import User

            try:
                assigned_to = User.objects.get(username=assign_to_username)
            except User.DoesNotExist as exc:
                raise CommandError(f"Usuario '{assign_to_username}' no existe.") from exc

        from core.config.config import close_connection, connect_to_sql_server

        sql_conn = connect_to_sql_server()
        if not sql_conn:
            raise CommandError("No se pudo conectar a SQL Server. Revisa .env.")

        try:
            cursor = sql_conn.cursor()
            self._print(f"Ejecutando consulta (TOP {limit})…", self.style.MIGRATE_HEADING)
            cursor.execute(SQL_TEMPLATE.format(limit=limit))
            rows = cursor.fetchall()
            self._print(f"✅ SQL Server devolvió {len(rows)} filas.\n", self.style.SUCCESS)
            if not rows:
                return

            if sample:
                self._print("─── Muestra del primer registro ───", self.style.MIGRATE_HEADING)
                sample_data = self._row_to_data(
                    rows[0], skip_logos=skip_logos, assigned_to=assigned_to
                )
                empty_mark = sample_data.pop("_empty_mark", False)
                for key, value in sample_data.items():
                    if key == "sign_image_bytes":
                        display = f"<{len(value)} bytes>" if value else None
                    elif isinstance(value, str) and len(value) > 80:
                        display = value[:77] + "…"
                    else:
                        display = value
                    self._print(f"  {key:<20} = {display!r}")
                if empty_mark:
                    self._print(
                        "  ⚠️  _empty_mark       = True (sin logo ni denominación → FIGURATIVE placeholder)"
                    )
                self._print("───────────────────────────────────")
                self._print("(--sample) Sin escritura en BD. Saliendo.")
                return

            validated = failed = 0
            created = updated = skipped_db = empty_marks = 0
            pending: list[dict] = []

            for idx, row in enumerate(rows, start=1):
                try:
                    data = self._row_to_data(row, skip_logos=skip_logos, assigned_to=assigned_to)
                    is_empty = data.pop("_empty_mark", False)
                    validated += 1

                    if verbose:
                        if is_empty:
                            self._print(
                                f"  [{idx:>4}/{len(rows)}] ⚠️  "
                                f"{data['file_number']:<22} "
                                f"sin logo ni denominación → FIGURATIVE placeholder "
                                f"ocpi={data['ocpi_status_code']!r}",
                                self.style.WARNING,
                            )
                        else:
                            self._print(
                                f"  [{idx:>4}/{len(rows)}] "
                                f"{data['file_number']:<22} "
                                f"{data['trademark_name'][:45]:<45} "
                                f"cl.{data['niza_class']:<3} ocpi={data['ocpi_status_code']!r}"
                            )
                    elif progress_every and idx % progress_every == 0:
                        self._print(f"  → leyendo fila {idx}/{len(rows)}…")

                    if is_empty:
                        empty_marks += 1

                    if not dry_run:
                        pending.append(data)
                        if len(pending) >= batch_size:
                            c, u, s = self._flush(pending, dry_run=False)
                            created += c
                            updated += u
                            skipped_db += s
                            pending.clear()
                            if not verbose:
                                self._print(
                                    f"  📦 lote cerrado en fila {idx}/{len(rows)} "
                                    f"(C={created} U={updated} S_db={skipped_db})"
                                )
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Fila %d falló: %s", idx, exc)
                    failed += 1
                    if verbose:
                        self._print(f"  [{idx:>4}/{len(rows)}] ❌ {exc}", self.style.ERROR)

            if not dry_run and pending:
                c, u, s = self._flush(pending, dry_run=False)
                created += c
                updated += u
                skipped_db += s

            self._print("")
            if dry_run:
                style = self.style.SUCCESS if failed == 0 else self.style.WARNING
                self._print(
                    f"✅ [DRY-RUN] {validated} validados, {failed} fallidos. Sin cambios en la BD.",
                    style,
                )
                if empty_marks:
                    self._print(
                        f"   ⚠️  {empty_marks} sin logo ni denominación "
                        f"(se importarían como FIGURATIVE placeholder).",
                        self.style.WARNING,
                    )
            else:
                style = (
                    self.style.SUCCESS if (failed == 0 and skipped_db == 0) else self.style.WARNING
                )
                self._print(
                    f"✅ Importación completada: "
                    f"{created} creados, {updated} actualizados, "
                    f"{skipped_db} con error de escritura, {failed} fallidos en conversión.",
                    style,
                )
                if empty_marks:
                    self._print(
                        f"   ⚠️  {empty_marks} importados sin logo ni denominación "
                        f"(FIGURATIVE placeholder; revisar manualmente en bandeja).",
                        self.style.WARNING,
                    )
        finally:
            close_connection(sql_conn)

    # ─────────────────────────────────────────────────────────────────────
    # Fila SQL → dict listo para el modelo
    # ─────────────────────────────────────────────────────────────────────

    def _row_to_data(self, row, *, skip_logos: bool, assigned_to) -> dict:
        (
            expediente,
            marca,
            titular,
            representante,
            logo,
            translation,
            classes_list,
            descriptions_list,
            estado_desc,
            estado_cod,
            fecha_presentacion,
        ) = row

        if not expediente:
            raise ValueError("Expediente vacío.")
        if fecha_presentacion is None:
            raise ValueError(f"Expediente {expediente} sin FILING_DATE ni INT_FILING_DATE.")

        classes = [int(c) for c in _split_csv(classes_list) if c.isdigit()]
        if not classes:
            raise ValueError(f"Expediente {expediente} sin clases de Niza.")

        descriptions = _split_pipe(descriptions_list)

        # ── Naturaleza del signo ───────────────────────────────────────────
        # El JOIN a CU.IP_LOGO es INNER (fila existe), pero LOGO_DATA puede
        # ser NULL o b'' en registros reales de OCPI. Por tanto:
        #   logo con bytes + palabra     → MIXED
        #   logo con bytes, sin palabra  → FIGURATIVE (figurativa pura)
        #   sin logo con bytes, con word → WORD (logo "vacío" se ignora)
        #   sin logo y sin palabra       → FIGURATIVE placeholder (registro OCPI vacío)
        # `skip_logos` NO influye en sign_type: solo decide si persistimos el PNG.
        has_visual = logo is not None and len(bytes(logo)) > 0
        has_word = bool(marca and str(marca).strip())

        if has_visual and has_word:
            sign_type = SignType.MIXED
        elif has_visual:
            sign_type = SignType.FIGURATIVE
        elif has_word:
            sign_type = SignType.WORD
        else:
            # Registro real de OCPI sin elementos analizables: importamos
            # como FIGURATIVE con placeholder para que el examinador lo vea
            # en la bandeja y decida manualmente. NO es un error.
            sign_type = SignType.FIGURATIVE

        # trademark_name: CharField(255) NOT NULL. Para figuras puras o vacías
        # usamos un marcador trazable con el número de expediente (único).
        if has_word:
            trademark_name = str(marca).strip()[:255]
        else:
            trademark_name = f"FIGURATIVA ({expediente})"[:255]

        # Descripción: prioriza la traducción oficial si existe.
        if translation:
            sign_description = str(translation).strip()
        elif not has_visual and not has_word:
            sign_description = (
                "Signo sin elemento denominativo ni imagen en OCPI. Revisar manualmente."
            )
        elif not has_word:
            sign_description = "Signo figurativo sin elemento denominativo."
        else:
            sign_description = ""

        # Notas: estado OCPI + flag si el registro está vacío.
        notes_parts: list[str] = []
        if estado_cod:
            notes_parts.append(f"Importado OCPI: {estado_cod!r} {estado_desc!r}")
        if not has_visual and not has_word:
            notes_parts.append("Sin logo ni denominación en OCPI: revisar manualmente.")
        ocpi_note = " | ".join(notes_parts)

        return {
            "file_number": str(expediente),
            "trademark_name": trademark_name,
            "applicant_name": str(titular).strip() if titular else "",
            "representative_name": str(representante).strip() if representante else "",
            "sign_image_bytes": None if (skip_logos or not has_visual) else bytes(logo),
            "sign_type": sign_type,
            "sign_description": sign_description,
            "classes": classes,
            "descriptions": descriptions,
            "niza_class": classes[0],
            "filed_at": fecha_presentacion,
            "ocpi_status_code": str(estado_cod or "").strip(),
            "ocpi_status_desc": str(estado_desc or "").strip(),
            "notes": ocpi_note,
            "assigned_to": assigned_to,
            # Solo para el resumen del comando; se elimina antes de persistir.
            "_empty_mark": (not has_visual and not has_word),
        }

    # ─────────────────────────────────────────────────────────────────────
    # Persistencia
    # ─────────────────────────────────────────────────────────────────────

    def _flush(self, batch: list[dict], *, dry_run: bool) -> tuple[int, int, int]:
        if dry_run:
            return (0, 0, 0)
        created = updated = skipped = 0
        with transaction.atomic():
            for data in batch:
                try:
                    c, u = self._upsert_exam(data)
                    created += c
                    updated += u
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Error al guardar %s: %s", data.get("file_number"), exc)
                    skipped += 1
        return created, updated, skipped

    def _upsert_exam(self, data: dict) -> tuple[int, int]:
        applicant = None
        if data["applicant_name"]:
            applicant, _ = Applicant.objects.get_or_create(name=data["applicant_name"])

        representative = None
        if data["representative_name"]:
            representative, _ = Representative.objects.get_or_create(
                name=data["representative_name"]
            )

        defaults = {
            "trademark_name": data["trademark_name"],
            "sign_type": data["sign_type"],
            "sign_description": data["sign_description"],
            "niza_class": data["niza_class"],
            "filed_at": data["filed_at"],
            "notes": data["notes"],
            "status": ExamStatus.PENDING,
        }
        if applicant is not None:
            defaults["applicant"] = applicant
        if representative is not None:
            defaults["representative"] = representative
        if data["assigned_to"] is not None:
            defaults["assigned_to"] = data["assigned_to"]

        # `applicant` es PROTECT+requerido: sin titular no se puede crear
        if applicant is None and not Exam.objects.filter(file_number=data["file_number"]).exists():
            raise ValueError(f"Expediente {data['file_number']} sin titular y no existe en BD.")

        exam, was_created = Exam.objects.update_or_create(
            file_number=data["file_number"],
            defaults=defaults,
        )

        if data["sign_image_bytes"] and was_created:
            ext = Path(data["file_number"]).suffix or ".png"
            exam.sign_image.save(
                f"{data['file_number'].replace('/', '_')}{ext}",
                ContentFile(data["sign_image_bytes"]),
                save=False,
            )
            exam.save(update_fields=["sign_image"])

        if data["classes"]:
            ExamProduct.objects.filter(exam=exam).delete()
            ExamProduct.objects.bulk_create(
                [
                    ExamProduct(
                        exam=exam,
                        niza_class=cls,
                        term=_truncate_term(
                            data["descriptions"][i]
                            if i < len(data["descriptions"]) and data["descriptions"][i]
                            else f"Clase {cls}"
                        ),
                    )
                    for i, cls in enumerate(data["classes"])
                ]
            )

        return (1, 0) if was_created else (0, 1)
