"""Fine-tune BETO para clasificar distintividad de signos marcarios.

Lee ``DistinctivenessFeedback`` (ground truth del examinador) y fine-tunea
un modelo BETO como clasificador de 4 clases.

Clases (deben coincidir con ``RealAIEngine._evaluate_with_bert``):
    0 = NONE    (genérico, Art. 16.1(b) Decreto-Ley 103/2025)
    1 = LOW     (descriptivo, Art. 16.1(c))
    2 = MEDIUM  (distintividad media)
    3 = HIGH    (altamente distintivo)

Resolución del modelo base (en este orden):
    1. ``--base-model`` explícito (ruta local o repo ID de HuggingFace).
    2. ``settings.BERT_MODEL_PATH`` si existe en disco (default: el modelo
       local que ya descargaste en ``backend/ai_models/bert-base-spanish-wwm-uncased/``).
    3. ``dccuchile/bert-base-spanish-wwm-uncased`` (repo de HuggingFace,
       se descarga si no está en caché).

Uso:
    # Ver estadísticas del dataset sin entrenar
    python scripts/train_distinctiveness_bert.py --dry-run

    # Entrenar con el modelo local de settings.BERT_MODEL_PATH
    python scripts/train_distinctiveness_bert.py --epochs 3

    # Forzar entrenamiento con pocas muestras
    python scripts/train_distinctiveness_bert.py --force --epochs 3

    # Usar otro modelo base (ruta local o repo de HuggingFace)
    python scripts/train_distinctiveness_bert.py --base-model /ruta/al/modelo
    python scripts/train_distinctiveness_bert.py --base-model dccuchile/bert-base-spanish-wwm-cased

    # Sobrescribir un modelo existente
    python scripts/train_distinctiveness_bert.py --overwrite

    # Usar otro settings module (p. ej. en CI)
    python scripts/train_distinctiveness_bert.py --settings=config.settings.test

Requisitos (instalar en el venv de ML, NO en producción):
    pip install transformers torch datasets scikit-learn accelerate
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ─────────────────────────────────────────────────────────────────────────────
# Bootstrap de Django
# ─────────────────────────────────────────────────────────────────────────────
#
# Este script vive en backend/scripts/, pero el paquete `config` vive en
# backend/. Sin el `sys.path.insert`, `import config` falla con
# ModuleNotFoundError.
#
# ADEMÁS, un script de ENTRENAMIENTO no puede correr contra SQLite en
# memoria: no tiene datos y siempre es un artefacto de haber corrido pytest
# en la misma sesión (OCPI_TEST_SQLITE=1 o DJANGO_SETTINGS_MODULE apuntando
# a config.settings.test). Por eso:
#   1. Limpiamos OCPI_TEST_SQLITE y TEST_DATABASE_URL incondicionalmente.
#   2. Resolvemos el settings module ANTES de django.setup(): --settings
#      explícito > default config.settings.dev (ignorando el entorno).
#   3. Hacemos django.setup() solo si aún no está configurado (en pytest,
#      pytest-django ya lo hizo con config.settings.test).
# ─────────────────────────────────────────────────────────────────────────────

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

os.environ.pop("OCPI_TEST_SQLITE", None)
os.environ.pop("TEST_DATABASE_URL", None)


def _resolve_settings_module() -> str:
    """Determina el settings module ANTES de django.setup().

    Orden de precedencia:
      1. ``--settings=XXX`` o ``--settings XXX`` en argv.
      2. ``config.settings.dev`` (default del script de entrenamiento).

    Nunca se respeta el valor del entorno: un script de entrenamiento debe
    leer la BD real, no la de tests.
    """
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--settings" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--settings="):
            return arg.split("=", 1)[1]
    return "config.settings.dev"


from django.conf import settings as _dj_settings  # noqa: E402

if not _dj_settings.configured:
    os.environ["DJANGO_SETTINGS_MODULE"] = _resolve_settings_module()
    import django  # noqa: E402

    django.setup()

# Silenciar warnings de HF antes de importar transformers
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import numpy as np  # noqa: E402  (import tardío intencional)

logger = logging.getLogger("train_distinctiveness")


# ════════════════════════════════════════════════════════════════════════════
# Constantes
# ════════════════════════════════════════════════════════════════════════════

LEVEL_TO_INT: dict[str, int] = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}
INT_TO_LEVEL: dict[int, str] = {v: k for k, v in LEVEL_TO_INT.items()}
NUM_LABELS = 4

# None = usar settings.BERT_MODEL_PATH (configurado en base.py).
# Si el settings no está disponible o la ruta no existe, cae al repo HF.
DEFAULT_BASE_MODEL: str | None = None
_FALLBACK_BASE_MODEL = "dccuchile/bert-base-spanish-wwm-uncased"

DEFAULT_MIN_SAMPLES = 20
DEFAULT_SEED = 42


def _resolve_base_model(cli_value: str | None) -> str:
    """Resuelve el modelo base con esta precedencia:

      1. ``--base-model`` explícito en CLI (ruta o repo ID).
      2. ``settings.BERT_MODEL_PATH`` si está definido Y existe en disco.
      3. ``_FALLBACK_BASE_MODEL`` (repo ID de HuggingFace → descarga).

    La comprobación de existencia evita que un ``BERT_MODEL_PATH`` mal
    configurado dispare una descarga silenciosa desde HuggingFace.
    """
    if cli_value:
        return cli_value

    try:
        candidate = getattr(_dj_settings, "BERT_MODEL_PATH", None)
    except Exception:  # noqa: BLE001
        candidate = None

    if candidate and Path(candidate).exists():
        return str(candidate)

    if candidate:
        logger.warning(
            "settings.BERT_MODEL_PATH=%r no existe en disco; se usará el repo "
            "de HuggingFace %r (descarga si no está en caché).",
            candidate,
            _FALLBACK_BASE_MODEL,
        )
    return _FALLBACK_BASE_MODEL


# ════════════════════════════════════════════════════════════════════════════
# Dataset builder
# ════════════════════════════════════════════════════════════════════════════


@dataclass
class TrainingSample:
    text: str
    label: int
    weight: float
    exam_id: str
    feedback_id: str
    feedback_type: str


@dataclass
class DatasetStats:
    samples: list[TrainingSample] = field(default_factory=list)
    skipped_no_feedback: int = 0
    skipped_no_text: int = 0

    @property
    def n(self) -> int:
        return len(self.samples)

    def class_distribution(self) -> dict[str, int]:
        counts = Counter(s.label for s in self.samples)
        return {INT_TO_LEVEL[i]: counts.get(i, 0) for i in range(NUM_LABELS)}

    def feedback_type_distribution(self) -> dict[str, int]:
        return dict(Counter(s.feedback_type for s in self.samples))


def _format_input_text(
    trademark_name: str | None,
    sign_description: str | None,
    products: list[Any],
) -> str:
    """Debe coincidir EXACTAMENTE con ``RealAIEngine._build_distinctiveness_text``.

    El test ``test_format_matches_engine`` verifica esta consistencia para
    evitar train/serve skew: si divergen, el modelo entrenado rendirá mal
    en producción aunque en validación parezca excelente.
    """

    def _term_of(p: Any) -> tuple[str, int]:
        if isinstance(p, tuple):
            return str(p[0] or ""), int(p[1] or 0)
        return (
            str(getattr(p, "term", "") or ""),
            int(getattr(p, "niza_class", 0) or 0),
        )

    products_str = ", ".join(f"{term} (Cl. {cls})" for term, cls in (_term_of(p) for p in products))
    return (
        f"Marca: {trademark_name or ''}. "
        f"Descripción: {sign_description or ''}. "
        f"Productos: {products_str}."
    )


def build_dataset() -> DatasetStats:
    """Construye el dataset leyendo el feedback MÁS RECIENTE por examen.

    Incluye ACCEPT, CORRECT y REJECT. El peso (sampling_weight) ya distingue
    los ejemplos difíciles (CORRECT/REJECT = 3.0) de los fáciles (ACCEPT = 1.0).

    Asume que Django ya está configurado por el bootstrap al inicio del
    módulo. En tests, pytest-django lo configura en
    ``pytest_load_initial_conftests``; el bootstrap del módulo es no-op.
    """
    from apps.distinctiveness.models import DistinctivenessFeedback
    from apps.exams.models import Exam

    stats = DatasetStats()

    # Exámenes con al menos un feedback
    exam_qs = (
        Exam.objects.filter(distinctiveness_feedback__isnull=False)
        .distinct()
        .prefetch_related("products")
    )

    # Un solo query para todos los feedbacks, ordenados por examen y -created_at.
    # El primero de cada examen es el "latest_for". Evita N+1.
    all_feedback = (
        DistinctivenessFeedback.objects.filter(exam__in=exam_qs)
        .order_by("exam_id", "-created_at")
        .select_related("exam")
    )

    seen_exams: set[str] = set()
    exam_by_id = {str(e.pk): e for e in exam_qs}

    for fb in all_feedback:
        exam_id = str(fb.exam_id)
        if exam_id in seen_exams:
            continue
        seen_exams.add(exam_id)

        exam = exam_by_id.get(exam_id)
        if exam is None:
            stats.skipped_no_feedback += 1
            continue

        text = _format_input_text(
            exam.trademark_name,
            exam.sign_description,
            list(exam.products.all()),
        )
        if not text.strip():
            stats.skipped_no_text += 1
            continue

        label = LEVEL_TO_INT.get(fb.corrected_level)
        if label is None:
            logger.warning(
                "Feedback %s tiene corrected_level inválido (%r); se omite.",
                fb.pk,
                fb.corrected_level,
            )
            continue

        stats.samples.append(
            TrainingSample(
                text=text,
                label=label,
                weight=float(fb.sampling_weight()),
                exam_id=exam_id,
                feedback_id=str(fb.pk),
                feedback_type=fb.feedback_type,
            )
        )

    return stats


# ════════════════════════════════════════════════════════════════════════════
# Dataset de PyTorch
# ════════════════════════════════════════════════════════════════════════════


def _make_dataset_class():
    """Importa torch/datasets y devuelve la clase Dataset (import diferido)."""
    from torch.utils.data import Dataset

    class DistinctivenessDataset(Dataset):
        def __init__(self, encodings, labels):
            self.encodings = encodings
            self.labels = labels

        def __getitem__(self, idx):
            item = {k: v[idx] for k, v in self.encodings.items()}
            item["labels"] = self.labels[idx]
            return item

        def __len__(self):
            return len(self.labels)

    return DistinctivenessDataset


# ════════════════════════════════════════════════════════════════════════════
# Trainer con WeightedRandomSampler
# ════════════════════════════════════════════════════════════════════════════


def _make_weighted_trainer():
    """Devuelve una subclase de Trainer que usa WeightedRandomSampler."""
    from torch.utils.data import DataLoader, WeightedRandomSampler
    from transformers import Trainer

    class WeightedTrainer(Trainer):
        def __init__(self, sample_weights: list[float] | None = None, **kwargs):
            super().__init__(**kwargs)
            self._sample_weights = sample_weights

        def get_train_dataloader(self):
            if not self._sample_weights:
                return super().get_train_dataloader()
            sampler = WeightedRandomSampler(
                weights=self._sample_weights,
                num_samples=len(self._sample_weights),
                replacement=True,
            )
            return DataLoader(
                self.train_dataset,
                batch_size=self.args.train_batch_size,
                sampler=sampler,
                collate_fn=self.data_collator,
                drop_last=self.args.dataloader_drop_last,
                num_workers=self.args.dataloader_num_workers,
                pin_memory=self.args.dataloader_pin_memory,
            )

    return WeightedTrainer


# ════════════════════════════════════════════════════════════════════════════
# Métricas
# ════════════════════════════════════════════════════════════════════════════


def _compute_metrics(eval_pred):
    from sklearn.metrics import accuracy_score, f1_score

    logits, labels = eval_pred
    preds = logits.argmax(axis=-1)
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "f1_macro": float(f1_score(labels, preds, average="macro", zero_division=0)),
        "f1_weighted": float(f1_score(labels, preds, average="weighted", zero_division=0)),
    }


# ════════════════════════════════════════════════════════════════════════════
# Entrenamiento
# ════════════════════════════════════════════════════════════════════════════


def _set_seeds(seed: int) -> None:
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _stratified_split(samples: list[TrainingSample], val_ratio: float, seed: int):
    """Split estratificado; cae a split aleatorio si una clase tiene < 2 muestras."""
    from sklearn.model_selection import train_test_split

    labels = [s.label for s in samples]
    can_stratify = all(labels.count(i) >= 2 for i in range(NUM_LABELS) if labels.count(i) > 0)
    indices = list(range(len(samples)))
    train_idx, val_idx = train_test_split(
        indices,
        test_size=val_ratio,
        random_state=seed,
        stratify=labels if can_stratify else None,
    )
    return [samples[i] for i in train_idx], [samples[i] for i in val_idx]


def train(args: argparse.Namespace) -> int:
    """Ejecuta el fine-tuning. Devuelve el exit code (0 = éxito)."""
    _set_seeds(args.seed)

    logger.info("1/6 Construyendo dataset desde la BD…")
    stats = build_dataset()
    logger.info(
        "    muestras=%d | clases=%s | feedback=%s",
        stats.n,
        stats.class_distribution(),
        stats.feedback_type_distribution(),
    )

    if stats.n == 0:
        logger.error(
            "No hay feedback en la BD. Los examinadores deben corregir al menos una predicción."
        )
        return 2
    if stats.n < args.min_samples and not args.force:
        logger.error(
            "Solo hay %d muestras (mínimo %d). Usa --force para entrenar igualmente.",
            stats.n,
            args.min_samples,
        )
        return 2

    logger.info("2/6 Splitting train/val…")
    train_samples, val_samples = _stratified_split(stats.samples, args.val_ratio, args.seed)
    logger.info("    train=%d val=%d", len(train_samples), len(val_samples))

    logger.info("3/6 Cargando modelo base y tokenizer…")
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    base_model = _resolve_base_model(args.base_model)
    is_local = Path(base_model).exists()
    logger.info(
        "    base_model=%s (%s)",
        base_model,
        "local" if is_local else "HuggingFace (descarga si no está en caché)",
    )

    tokenizer = AutoTokenizer.from_pretrained(base_model)
    model = AutoModelForSequenceClassification.from_pretrained(base_model, num_labels=NUM_LABELS)

    logger.info("4/6 Tokenizando…")
    train_encodings = tokenizer(
        [s.text for s in train_samples],
        truncation=True,
        padding=True,
        max_length=512,
    )
    val_encodings = tokenizer(
        [s.text for s in val_samples],
        truncation=True,
        padding=True,
        max_length=512,
    )

    DistinctivenessDataset = _make_dataset_class()
    train_ds = DistinctivenessDataset(train_encodings, [s.label for s in train_samples])
    val_ds = DistinctivenessDataset(val_encodings, [s.label for s in val_samples])
    train_weights = [s.weight for s in train_samples]

    logger.info("5/6 Configurando entrenamiento…")
    from transformers import TrainingArguments

    version = f"bert-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    output_dir = Path(args.output_root) / version
    output_dir.mkdir(parents=True, exist_ok=True)

    training_args = TrainingArguments(
        output_dir=str(output_dir / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        learning_rate=args.lr,
        weight_decay=0.01,
        warmup_ratio=0.1,
        logging_dir=str(output_dir / "logs"),
        logging_steps=10,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="f1_macro",
        greater_is_better=True,
        report_to="none",
        seed=args.seed,
    )

    WeightedTrainer = _make_weighted_trainer()
    trainer = WeightedTrainer(
        sample_weights=train_weights,
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        compute_metrics=_compute_metrics,
    )

    logger.info(
        "6/6 Entrenando (%d épocas, device=%s)…",
        args.epochs,
        "cuda" if _cuda_available() else "cpu",
    )
    trainer.train()

    logger.info("Guardando modelo en %s…", output_dir)
    model.save_pretrained(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    metrics = trainer.evaluate()
    metadata = {
        "model_version": version,
        "base_model": base_model,
        "base_model_is_local": is_local,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "n_samples": stats.n,
        "n_train": len(train_samples),
        "n_val": len(val_samples),
        "class_distribution": stats.class_distribution(),
        "feedback_type_distribution": stats.feedback_type_distribution(),
        "label_mapping": LEVEL_TO_INT,
        "eval_metrics": {k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))},
        "hyperparameters": {
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "learning_rate": args.lr,
            "val_ratio": args.val_ratio,
            "seed": args.seed,
        },
    }
    (output_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Copia a "current" para que RealAIEngine la encuentre
    current_dir = Path(args.output_root) / "distinctiveness_bert"
    if current_dir.exists() and not args.overwrite:
        logger.warning(
            "%s ya existe. Usa --overwrite para reemplazarlo. El modelo nuevo está en %s.",
            current_dir,
            output_dir,
        )
    else:
        if current_dir.is_symlink() or current_dir.is_file():
            current_dir.unlink()
        elif current_dir.exists():
            import shutil

            shutil.rmtree(current_dir)
        import shutil

        shutil.copytree(output_dir, current_dir)
        logger.info("Modelo activo actualizado: %s", current_dir)

    logger.info("✓ Entrenamiento completado: %s", output_dir)
    return 0


def _cuda_available() -> bool:
    try:
        import torch

        return torch.cuda.is_available()
    except ImportError:
        return False


# ════════════════════════════════════════════════════════════════════════════
# CLI
# ════════════════════════════════════════════════════════════════════════════


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="Solo imprime stats del dataset.")
    parser.add_argument("--force", action="store_true", help="Entrenar aunque haya pocas muestras.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Sobrescribir distinctiveness_bert/ existente.",
    )
    parser.add_argument(
        "--settings",
        default=None,
        help=(
            "Settings module (default: config.settings.dev). "
            "Ya se aplicó antes de django.setup(); este flag existe para que "
            "argparse no rechace el argumento."
        ),
    )
    parser.add_argument(
        "--base-model",
        default=None,
        help=(
            "Ruta local o repo ID de HuggingFace. "
            "Default: settings.BERT_MODEL_PATH si existe en disco, "
            f"si no {_FALLBACK_BASE_MODEL}."
        ),
    )
    parser.add_argument("--output-root", default="ml_models")
    parser.add_argument("--min-samples", type=int, default=DEFAULT_MIN_SAMPLES)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    logger.info(
        "Settings module activo: %s",
        os.environ.get("DJANGO_SETTINGS_MODULE", "<no definido>"),
    )

    if args.dry_run:
        stats = build_dataset()
        print("\n=== Dataset de distintividad ===")
        print(f"Muestras totales: {stats.n}")
        print(f"Distribución por clase: {stats.class_distribution()}")
        print(f"Distribución por tipo de feedback: {stats.feedback_type_distribution()}")
        print(f"Exámenes sin feedback: {stats.skipped_no_feedback}")
        print(f"Exámenes con texto vacío: {stats.skipped_no_text}")
        if stats.n > 0:
            print("\nPrimera muestra:")
            print(f"  text:   {stats.samples[0].text}")
            print(f"  label:  {stats.samples[0].label} ({INT_TO_LEVEL[stats.samples[0].label]})")
            print(f"  weight: {stats.samples[0].weight}")
            print(f"  type:   {stats.samples[0].feedback_type}")
        return 0

    return train(args)


if __name__ == "__main__":
    sys.exit(main())
