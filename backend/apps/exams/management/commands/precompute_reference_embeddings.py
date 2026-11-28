"""Precomputa (incremental) embeddings de marcas para búsqueda de interferencias.

Fuente configurable con ``--status``:
  - ``--status approved``  → solo Exam(APPROVED). Catálogo curado (recomendado
                             para producción: solo marcas validadas por humano).
  - ``--status all``       → TODOS los Exam con ``trademark_name`` no vacío.
                             Incluye PENDING, IN_ANALYSIS, AI_COMPLETED, etc.
                             Útil para bootstrap: tienes catálogo desde el día 1.
  - ``--status pending,approved``  → lista explícita de estados.

Por defecto: ``all`` (procesa todas las marcas de la BD).

Incremental (siempre activo):
  - Solo codifica las refs NUEVAS o MODIFICADAS (detectadas por ``id`` +
    ``text_hash``). Las existentes se conservan sin re-calcular.
  - Elimina del ``.npy`` las refs que ya no cumplen el filtro (p. ej. un
    APPROVED que pasó a REJECTED).

Modo ``--force``: rebuild completo. Obligatorio tras cambiar de modelo semántico.

Uso:
    python manage.py precompute_reference_embeddings
        # Incremental con --status all (default).
        # Primera vez: codifica todas las marcas de la BD (~N × 100 ms).
        # Siguientes: solo las nuevas/modificadas (~1-2 s si no hay cambios).

    python manage.py precompute_reference_embeddings --status approved
        # Solo marcas aprobadas por humano.

    python manage.py precompute_reference_embeddings --status all --force
        # Rebuild completo de todas las marcas.

    python manage.py precompute_reference_embeddings --dry-run
        # Muestra qué haría sin tocar disco.

Genera en ``ML_MODEL_PATH/reference_embeddings/``:
  - ``meta.json``:       metadatos + ``text_hash`` de cada ref.
  - ``embeddings.npy``:  ndarray (N, dim) float32.
  - ``manifest.json``:   {count, dim, model_version, generated_at, mode, status_filter}.
"""

import hashlib
import json
from datetime import datetime, timezone as dt_timezone
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q

from apps.ai_engine.registry import get_ai_engine
from apps.exams.models import Exam, ExamStatus
from apps.exams.services import _safe_file_path


def _text_hash(name: str, description: str) -> str:
    text = f"{name}. {description}".strip() or name
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_existing(meta_path: Path, emb_path: Path) -> tuple[list[dict], np.ndarray | None]:
    if not (meta_path.exists() and emb_path.exists()):
        return [], None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        emb = np.load(emb_path)
        if len(meta) != emb.shape[0]:
            return [], None
        return meta, emb
    except Exception:
        return [], None


def _build_qs(status_filter: str):
    """Construye el queryset de refs según el filtro de estado.

    ``status_filter``:
      - "all": todos los Exam con trademark_name no vacío.
      - "approved": solo Exam(APPROVED).
      - "a,b,c": lista CSV de estados válidos.
    """
    base = Exam.objects.select_related("applicant").only(
        "id",
        "trademark_name",
        "niza_class",
        "sign_description",
        "sign_image",
        "file_number",
        "phonetic_key",
        "applicant__name",
    )

    sf = (status_filter or "all").strip().lower()
    if sf == "all":
        # Todos los que tengan al menos nombre. Los FIGURATIVE sin nombre
        # (trademark_name=None) quedan fuera: sin texto no hay embedding útil.
        qs = base.exclude(Q(trademark_name__isnull=True) | Q(trademark_name=""))
    elif sf == "approved":
        qs = base.filter(status=ExamStatus.APPROVED)
    else:
        statuses = [s.strip() for s in sf.split(",") if s.strip()]
        valid = {choice for choice, _ in ExamStatus.choices}
        invalid = [s for s in statuses if s not in valid]
        if invalid:
            raise ValueError(f"Estados inválidos: {invalid}. Válidos: {sorted(valid)}")
        qs = base.filter(status__in=statuses).exclude(
            Q(trademark_name__isnull=True) | Q(trademark_name="")
        )
    return qs.order_by("id")


class Command(BaseCommand):
    help = "Precomputa (incremental) embeddings de marcas para búsqueda de interferencias."

    def add_arguments(self, parser):
        parser.add_argument(
            "--status",
            type=str,
            default="all",
            help=(
                "Filtro de estado: 'all' (default, todas las marcas con nombre), "
                "'approved' (solo aprobadas), o lista CSV 'pending,approved'."
            ),
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=32,
            help="Tamaño de batch para sentence-transformers (default 32).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Rebuild completo. Obligatorio tras cambiar de modelo semántico.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Muestra qué haría sin escribir archivos.",
        )

    def handle(self, *args, **opts):
        base = Path(settings.ML_MODEL_PATH)
        if not base.is_absolute():
            base = Path(settings.BASE_DIR) / base
        out_dir = base / "reference_embeddings"
        out_dir.mkdir(parents=True, exist_ok=True)
        meta_path = out_dir / "meta.json"
        emb_path = out_dir / "embeddings.npy"
        manifest_path = out_dir / "manifest.json"

        status_filter = opts["status"]
        try:
            qs = _build_qs(status_filter)
        except ValueError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            return

        # ---- Modelo semántico ----
        engine = get_ai_engine()
        model = engine.semantic_model  # type: ignore[attr-defined]
        if model is None:
            self.stderr.write(
                self.style.ERROR(
                    "Modelo semántico no cargado. Revisa ML_MODEL_PATH/semantic/ "
                    "o AI_ALLOW_HEURISTIC_FALLBACK."
                )
            )
            return
        current_model_version = str(getattr(engine, "model_version", "unknown"))

        # ---- Cargar existentes ----
        if opts["force"]:
            existing_meta, existing_emb = [], None
            self.stdout.write("Modo --force: rebuild completo.")
        else:
            existing_meta, existing_emb = _load_existing(meta_path, emb_path)
            if existing_meta and not opts["force"]:
                old_manifest = (
                    json.loads(manifest_path.read_text(encoding="utf-8"))
                    if manifest_path.exists()
                    else {}
                )
                old_model = old_manifest.get("model_version", "")
                old_filter = old_manifest.get("status_filter", "approved")
                # Rebuild si cambió el modelo O si cambió el filtro de estado
                # (un filtro distinto = conjunto distinto de refs esperadas).
                if old_model and old_model != current_model_version:
                    self.stdout.write(
                        self.style.WARNING(
                            f"Modelo cambió ({old_model} → {current_model_version}). "
                            "Rebuild completo automático."
                        )
                    )
                    existing_meta, existing_emb = [], None
                elif old_filter != status_filter:
                    self.stdout.write(
                        self.style.WARNING(
                            f"Filtro de estado cambió ({old_filter} → {status_filter}). "
                            "Rebuild completo para alinear con el nuevo filtro."
                        )
                    )
                    existing_meta, existing_emb = [], None

        existing_by_id: dict[str, tuple[dict, np.ndarray]] = {}
        if existing_meta and existing_emb is not None:
            for i, m in enumerate(existing_meta):
                existing_by_id[str(m["id"])] = (m, existing_emb[i])

        # ---- Clasificar ----
        to_encode: list[tuple[dict, str]] = []
        kept: list[tuple[dict, np.ndarray]] = []
        current_ids: set[str] = set()

        for exam in qs.iterator(chunk_size=500):
            exam_id = str(exam.pk)
            current_ids.add(exam_id)
            name = exam.trademark_name or ""
            desc = exam.sign_description or ""
            new_hash = _text_hash(name, desc)
            meta_entry = {
                "id": exam_id,
                "name": name,
                "niza_class": exam.niza_class,
                "description": desc,
                "holder": exam.applicant.name if exam.applicant else "",
                "registration_number": exam.file_number,
                "image_path": _safe_file_path(exam.sign_image),
                "phonetic_key": getattr(exam, "phonetic_key", "") or "",
                "text_hash": new_hash,
            }
            prev = existing_by_id.get(exam_id)
            if prev is None or prev[0].get("text_hash") != new_hash:
                to_encode.append((meta_entry, f"{name}. {desc}".strip() or name))
            else:
                kept.append((meta_entry, prev[1]))

        removed_ids = set(existing_by_id) - current_ids
        removed_count = len(removed_ids)
        total_after = len(kept) + len(to_encode)

        self.stdout.write(
            f"Filtro: --status={status_filter} | "
            f"Refs actuales: {total_after} "
            f"(conservar={len(kept)}, codificar={len(to_encode)}, "
            f"eliminar={removed_count})"
        )

        if opts["dry_run"]:
            self.stdout.write(self.style.WARNING("--dry-run: sin cambios en disco."))
            return

        if total_after == 0:
            for p in (meta_path, emb_path, manifest_path):
                p.unlink(missing_ok=True)
            self.stdout.write(
                self.style.WARNING(
                    "Sin refs que cumplan el filtro. Archivos eliminados. "
                    "El worker usará modo on-the-fly."
                )
            )
            return

        # ---- Encode de nuevos/modificados ----
        new_vectors: list[np.ndarray] = []
        if to_encode:
            self.stdout.write(f"Codificando {len(to_encode)} refs nuevas/modificadas...")
            texts = [t for _, t in to_encode]
            vectors = model.encode(
                texts,
                batch_size=opts["batch_size"],
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=True,
            )
            vectors_arr = np.asarray(vectors, dtype=np.float32)
            if vectors_arr.ndim != 2 or vectors_arr.shape[0] != len(texts):
                self.stderr.write(
                    self.style.ERROR(
                        f"Shape inesperado: {vectors_arr.shape} "
                        f"(esperado ({len(texts)}, dim)). Abortando."
                    )
                )
                return
            new_vectors = [vectors_arr[i] for i in range(vectors_arr.shape[0])]

        # ---- Ensamblar ----
        final: list[tuple[dict, np.ndarray]] = list(kept)
        for (meta_entry, _), vec in zip(to_encode, new_vectors):
            final.append((meta_entry, vec))
        final.sort(key=lambda x: x[0]["id"])

        meta_out = [m for m, _ in final]
        emb_out = np.stack([e for _, e in final]).astype(np.float32)

        # ---- Persistir ----
        meta_path.write_text(json.dumps(meta_out, ensure_ascii=False), encoding="utf-8")
        np.save(emb_path, emb_out)
        manifest_path.write_text(
            json.dumps(
                {
                    "count": len(meta_out),
                    "dim": int(emb_out.shape[1]),
                    "model_version": current_model_version,
                    "generated_at": datetime.now(dt_timezone.utc).isoformat(),
                    "mode": "incremental" if existing_meta else "full",
                    "status_filter": status_filter,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"OK: {len(meta_out)} refs, embeddings {emb_out.shape} "
                f"({emb_out.nbytes / 1024 / 1024:.1f} MB) → {emb_path} "
                f"(encode: {len(to_encode)}, eliminadas: {removed_count})"
            )
        )
