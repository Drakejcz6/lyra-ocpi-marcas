"""Precomputa los embeddings del glosario Niza vigente y los persiste a disco.

Uso:
    python manage.py precompute_niza_embeddings

Genera dos archivos en ``ML_MODEL_PATH/niza_precomputed/``:
  - ``meta.json``:       [{"term": str, "niza_class": int}, ...]  (~1 MB)
  - ``embeddings.npy``:  ndarray (N, dim) float32                 (~47 MB con 15k términos)

Se ejecuta UNA vez por edición de Niza. Después, el worker carga estos
archivos en <1s (en lugar de codificar 15k términos en ~4 min).
Re-ejecutar tras cambiar de edición o tras re-entrenar el modelo semántico.
"""

import json
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand

from apps.ai_engine.registry import get_ai_engine
from apps.niza.models import NiceEdition, NiceTerm


class Command(BaseCommand):
    help = "Precomputa embeddings del glosario Niza vigente y los guarda a disco."

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-size", type=int, default=32, help="Batch de sentence-transformers."
        )
        parser.add_argument(
            "--force", action="store_true", help="Regenera aunque existan los archivos."
        )

    def handle(self, *args, **opts):
        base = Path(settings.ML_MODEL_PATH)
        if not base.is_absolute():
            base = Path(settings.BASE_DIR) / base
        out_dir = base / "niza_precomputed"
        out_dir.mkdir(parents=True, exist_ok=True)
        meta_path = out_dir / "meta.json"
        emb_path = out_dir / "embeddings.npy"

        if meta_path.exists() and emb_path.exists() and not opts["force"]:
            self.stdout.write(
                self.style.WARNING(
                    f"Ya existen {meta_path} y {emb_path}. Usa --force para regenerar."
                )
            )
            return

        edition = NiceEdition.objects.filter(is_current=True).first()
        if edition is None:
            self.stderr.write(self.style.ERROR("Sin edición Niza vigente."))
            return

        rows = list(
            NiceTerm.objects.filter(edition=edition)
            .select_related("nice_class")
            .values("term_normalized", "nice_class__number")
        )
        if not rows:
            self.stderr.write(self.style.ERROR("Sin términos en la edición vigente."))
            return

        terms = [r["term_normalized"] for r in rows]
        classes = [r["nice_class__number"] for r in rows]
        self.stdout.write(f"Codificando {len(terms)} términos (Niza {edition.year})...")

        engine = get_ai_engine()
        model = engine.semantic_model  # type: ignore[attr-defined]
        if model is None:
            self.stderr.write(
                self.style.ERROR(
                    "Modelo semántico no cargado. Revisa AI_ALLOW_HEURISTIC_FALLBACK "
                    "o la presencia del modelo en ML_MODEL_PATH/semantic/."
                )
            )
            return

        vectors = model.encode(
            terms,
            batch_size=opts["batch_size"],
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=True,
        )
        embeddings = np.asarray(vectors, dtype=np.float32)

        meta_path.write_text(
            json.dumps(
                [{"term": t, "niza_class": c} for t, c in zip(terms, classes)],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        np.save(emb_path, embeddings)

        self.stdout.write(
            self.style.SUCCESS(f"OK: {len(terms)} términos, {embeddings.shape} → {emb_path}")
        )
