"""Tarea Celery del análisis de IA completo (idempotente, con reintentos).

Instrumentación: cada etapa loguea su duración en `INFO` con el prefijo
`[analysis <exam8>]`, de modo que se puede seguir en vivo con:

    tail -f /var/log/celery/worker.log | grep --line-buffered "\\[analysis"

Progreso fino: se pasa un `_progress_cb` al motor para que `validate_niza`
y `analyze_interferences` reporten sub-progreso (no solo los 6 hitos fijos).
El usuario ve el número moverse durante las etapas lentas (batch Niza 2-4
min, scoring de refs si hay >500). Sin el callback, se mantiene el
comportamiento antiguo de 6 saltos discretos.

Warmup del motor (fix cold-start): antes de `analyze_interferences`, se
invoca `engine.warmup()` si existe. En `RealAIEngine` esto paga el import
de torch + sentence_transformers + carga del modelo semántico (~15-40 s
según OS/CPU). El coste se paga UNA vez por proceso, con la UI mostrando
"Preparando motor de IA" en lugar de un 15 % clavado durante un minuto.
En el worker de larga vida, el coste lo absorbe `worker_ready`
(ver `config/celery.py`): el primer job del worker ya encuentra el motor
caliente.

Catálogos: ``glossary`` y ``reference_trademarks`` se cargan UNA VEZ por
proceso del worker con ``@lru_cache``. El glosario usa el precomputed en
disco si existe (``niza_precomputed/``); las refs usan
``reference_embeddings/``. Regenerar con:
    python manage.py precompute_niza_embeddings
    python manage.py precompute_reference_embeddings
"""

import json
import logging
import time
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from celery import Task, shared_task
from django.conf import settings
from django.utils import timezone

from apps.ai_engine.registry import get_ai_engine
from apps.audit.services import AuditAction, record_audit_event
from apps.common.jobs import update_job
from apps.common.locks import acquire_lock, release_lock
from apps.distinctiveness.services import save_distinctiveness
from apps.documents.services import run_power_validation
from apps.exams.models import Exam, ExamStatus
from apps.exams.services import (
    ANALYSIS_LOCK_TTL_SECONDS,
    build_engine_context,
    compute_ai_confidence,
)
from apps.interference.services import save_interferences
from apps.niza.services import save_niza_validation

if TYPE_CHECKING:  # pragma: no cover
    from apps.distinctiveness.models import DistinctivenessResult
    from apps.documents.models import PowerValidation
    from apps.niza.models import NizaValidation

logger = logging.getLogger("ocpi.exams")

REVIEW_THRESHOLD = 0.7  # 70% en escala 0-1 (ver compute_ai_confidence)


# =============================================================================
# Catálogos cacheados por proceso (Opción A)
# =============================================================================


@lru_cache(maxsize=1)
def _load_glossary_cached() -> tuple[dict[str, Any], ...]:
    """Catálogo Niza con embeddings precomputados si están en disco."""
    try:
        import numpy as np

        base = Path(settings.ML_MODEL_PATH)
        if not base.is_absolute():
            base = Path(settings.BASE_DIR) / base
        meta_path = base / "niza_precomputed" / "meta.json"
        emb_path = base / "niza_precomputed" / "embeddings.npy"
        if meta_path.exists() and emb_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            embeddings = np.load(emb_path)
            if len(meta) == embeddings.shape[0]:
                data = tuple(
                    {
                        "term": m["term"],
                        "niza_class": m["niza_class"],
                        "embedding": embeddings[i],
                    }
                    for i, m in enumerate(meta)
                )
                logger.info("Glosario Niza (precomputed) cargado: %d términos.", len(data))
                return data
            logger.warning(
                "Precomputed Niza size mismatch (%d meta vs %d embeddings); cayendo a DB.",
                len(meta),
                embeddings.shape[0],
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo cargando precomputed Niza: %s; cayendo a DB.", exc)

    try:
        from apps.niza.models import NiceEdition, NiceTerm
    except ImportError as exc:  # noqa: BLE001
        logger.warning("App niza no disponible (%s); validate_niza devolverá vacío.", exc)
        return ()
    try:
        edition = NiceEdition.objects.filter(is_current=True).first()
        if edition is None:
            logger.warning("Sin edición Niza vigente; validate_niza devolverá vacío.")
            return ()
        qs = (
            NiceTerm.objects.filter(edition=edition)
            .select_related("nice_class")
            .values("term_normalized", "nice_class__number")
        )
        data = tuple(
            {"term": r["term_normalized"], "niza_class": r["nice_class__number"]} for r in qs
        )
        logger.info(
            "Glosario Niza %s cargado desde DB: %d términos.",
            edition.year,
            len(data),
        )
        return data
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo cargando glosario Niza: %s.", exc)
        return ()


@lru_cache(maxsize=1)
def _load_reference_trademarks_cached() -> tuple[dict[str, Any], ...]:
    """Marcas de referencia, con embeddings precomputados si están en disco."""
    try:
        import numpy as np

        base = Path(settings.ML_MODEL_PATH)
        if not base.is_absolute():
            base = Path(settings.BASE_DIR) / base
        meta_path = base / "reference_embeddings" / "meta.json"
        emb_path = base / "reference_embeddings" / "embeddings.npy"
        if meta_path.exists() and emb_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            embeddings = np.load(emb_path)
            if len(meta) == embeddings.shape[0]:
                data = tuple({**m, "embedding": embeddings[i]} for i, m in enumerate(meta))
                logger.info(
                    "Marcas de referencia (precomputed) cargadas: %d refs.",
                    len(data),
                )
                return data
            logger.warning(
                "Reference embeddings size mismatch (%d meta vs %d embeddings); cayendo a DB.",
                len(meta),
                embeddings.shape[0],
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo cargando reference_embeddings precomputed: %s; cayendo a DB.", exc)

    try:
        from django.db.models import Q
        from apps.exams.models import Exam
        from apps.exams.services import _safe_file_path

        qs = (
            Exam.objects.exclude(Q(trademark_name__isnull=True) | Q(trademark_name=""))
            .select_related("applicant")
            .only(
                "trademark_name",
                "niza_class",
                "sign_description",
                "sign_image",
                "file_number",
                "phonetic_key",
                "applicant__name",
            )
        )
        data = tuple(
            {
                "name": exam.trademark_name or "",
                "niza_class": exam.niza_class,
                "description": exam.sign_description or "",
                "holder": exam.applicant.name if exam.applicant else "",
                "image_path": _safe_file_path(exam.sign_image),
                "registration_number": exam.file_number,
                "source": "NATIONAL",
                "phonetic_key": getattr(exam, "phonetic_key", "") or "",
            }
            for exam in qs
        )
        logger.info("Marcas de referencia (DB, sin embeddings): %d refs.", len(data))
        return data
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo cargando marcas de referencia: %s.", exc)
        return ()


# =============================================================================
# Helpers
# =============================================================================


def _compute_power_score(power: "PowerValidation") -> float:
    """Puntaje del poder en escala 0.0–1.0."""

    def _severity(issue: Any) -> str:
        if isinstance(issue, dict):
            return str(issue.get("severity", ""))
        return str(getattr(issue, "severity", "") or "")

    issues = power.issues or []
    has_error = any(_severity(issue) == "ERROR" for issue in issues)
    if not has_error:
        return 1.0
    return float(power.ocr_confidence or 0.0) * 0.5


def _revert_exam_on_failure(exam_id: str) -> None:
    """Devuelve el examen a PENDING si el análisis falló en IN_ANALYSIS/QUEUED."""
    exam = Exam.objects.filter(pk=exam_id).first()
    if exam is None:
        return
    if exam.status in (ExamStatus.IN_ANALYSIS, ExamStatus.QUEUED):
        exam.status = ExamStatus.PENDING
        exam.add_status_event(ExamStatus.PENDING, actor="sistema", note="Análisis fallido")
        exam.save(update_fields=["status", "updated_at"])


def _warmup_engine_safe(engine: Any) -> None:
    """Paga el cold start del motor si expone ``warmup()`` (idempotente).

    No loguea tiempos: el caller lo hace con `_timed("engine_warmup")` para
    que el elapsed sea consistente con el resto de milestones de la tarea.
    Un fallo aquí degrada al comportamiento anterior (lazy init dentro de
    analyze_interferences), no aborta el análisis.
    """
    warmup = getattr(engine, "warmup", None)
    if not callable(warmup):
        return
    try:
        warmup()
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "[analysis] engine_warmup falló (degradando a lazy init): %s",
            str(exc)[:200],
        )


# =============================================================================
# Task
# =============================================================================


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    acks_late=True,
    name="apps.exams.tasks.run_analysis",
)
def run_analysis(self: Task, exam_id: str, job_id: str, lock_token: str | None = None) -> None:
    """Ejecuta las 4 etapas del motor de IA y consolida el score del examen.

    Idempotente; el lock `analysis:{exam_id}` (TTL 600 s) evita duplicados.
    """
    t0 = time.perf_counter()
    short = exam_id[:8]

    def _timed(label: str) -> None:
        logger.info("[analysis %s] %s: %.2fs", short, label, time.perf_counter() - t0)

    def _progress_cb(pct: int, stage: str) -> None:
        """Traduce el callback del motor a updates del job.

        El motor no conoce `job_id`; este closure lo captura. `update_job` es
        idempotente y barato (Redis/DB). Errores del callback no rompen el job.
        """
        try:
            update_job(job_id, progress=max(0, min(100, int(pct))), stage=stage)
        except Exception:  # noqa: BLE001
            pass

    logger.info(
        "[analysis %s] START job=%s lock_token=%s",
        short,
        job_id,
        (lock_token[:8] + "…") if lock_token else "<none>",
    )

    lock_name = f"analysis:{exam_id}"
    if not lock_token:
        lock_token = acquire_lock(lock_name, ANALYSIS_LOCK_TTL_SECONDS)
        if lock_token is None:
            logger.warning(
                "Análisis duplicado para el examen %s: otro proceso lo ejecuta; se omite.",
                exam_id,
            )
            return
        logger.info("[analysis %s] lock acquired=%s…", short, lock_token[:8])
    else:
        logger.info("[analysis %s] lock reused (transferido por start_analysis)", short)

    try:
        update_job(job_id, status="RUNNING", progress=5, stage="Cargando expediente")
        exam = (
            Exam.objects.select_related("applicant", "representative", "assigned_to")
            .prefetch_related("products")
            .get(pk=exam_id)
        )
        _timed("load_exam")

        glossary = _load_glossary_cached()
        reference_trademarks = _load_reference_trademarks_cached()
        _timed(f"load_catalogs (glossary={len(glossary)}, refs={len(reference_trademarks)})")

        ctx = build_engine_context(
            exam,
            reference_trademarks=reference_trademarks,
            glossary=glossary,
        )
        _timed("build_context")

        engine = get_ai_engine()
        _timed("get_ai_engine")

        # ----------------------------------------------- warmup del motor
        # Paga el cold start (import torch + sentence_transformers + carga
        # del modelo semántico) ANTES de analyze_interferences. La UI ve
        # "Preparando motor de IA" en lugar de un 15 % clavado durante ~40 s.
        update_job(job_id, progress=10, stage="Preparando motor de IA")
        _warmup_engine_safe(engine)
        _timed("engine_warmup")

        # ------------------------------------------------------- interferencias
        update_job(job_id, progress=15, stage="Interferencias")
        result_int = engine.analyze_interferences(ctx, progress_cb=_progress_cb)
        _timed(f"analyze_interferences ({len(result_int.items)} items)")

        save_interferences(exam, result_int)
        _timed("save_interferences")

        # ---------------------------------------------------------------- niza
        update_job(job_id, progress=45, stage="Clasificación de Niza")
        result_niza = engine.validate_niza(ctx, progress_cb=_progress_cb)
        _timed(f"validate_niza ({len(result_niza.items)} items)")

        niza: NizaValidation = save_niza_validation(exam, result_niza)
        _timed("save_niza")

        # ------------------------------------------------------- distintividad
        update_job(job_id, progress=65, stage="Distintividad")
        result_dist = engine.evaluate_distinctiveness(ctx)
        _timed("evaluate_distinctiveness")

        dist: DistinctivenessResult = save_distinctiveness(exam, result_dist)
        _timed("save_distinctiveness")

        # ------------------------------------------------------------- poder
        update_job(job_id, progress=80, stage="Documentación de poder")
        power: PowerValidation = run_power_validation(exam, engine, ctx)
        _timed("run_power_validation")

        # ------------------------------------------------- consolidación score
        power_score = _compute_power_score(power)
        max_interference_100 = min(
            max((item.score for item in result_int.items), default=0.0), 100.0
        )
        max_interference = max_interference_100 / 100.0

        niza_overall_raw = float(niza.overall_confidence)
        niza_overall = niza_overall_raw / 100.0 if niza_overall_raw > 1.0 else niza_overall_raw
        distinct_confidence_raw = float(dist.confidence)
        distinct_confidence = (
            distinct_confidence_raw / 100.0
            if distinct_confidence_raw > 1.0
            else distinct_confidence_raw
        )

        exam.ai_confidence = compute_ai_confidence(
            niza_overall=niza_overall,
            distinct_confidence=distinct_confidence,
            power_score=power_score,
            max_interference=max_interference,
        )
        exam.requires_human_review = exam.ai_confidence < REVIEW_THRESHOLD
        exam.status = ExamStatus.AI_COMPLETED
        exam.last_analysis_at = timezone.now()
        exam.add_status_event(ExamStatus.AI_COMPLETED, actor="sistema")
        exam.save(
            update_fields=[
                "ai_confidence",
                "requires_human_review",
                "status",
                "last_analysis_at",
                "updated_at",
            ]
        )
        _timed("persist_exam")

        from apps.dashboard.services import invalidate_dashboard_cache

        invalidate_dashboard_cache()
        _timed("invalidate_dashboard_cache")

        record_audit_event(
            action=AuditAction.ANALYSIS_COMPLETED,
            resource_type="exam",
            resource_id=str(exam.pk),
            actor=None,
            target=exam.file_number,
            payload={
                "aiConfidence": exam.ai_confidence,
                "requiresHumanReview": exam.requires_human_review,
            },
        )
        _timed("audit")

        update_job(
            job_id,
            status="DONE",
            progress=100,
            stage="Completado",
            result={"examId": str(exam.pk), "aiConfidence": float(exam.ai_confidence)},
        )
        _timed("TOTAL")

    except Exception as exc:
        logger.exception(
            "[analysis %s] FAILED tras %.2fs: %s",
            short,
            time.perf_counter() - t0,
            str(exc)[:200],
        )
        update_job(job_id, status="FAILED", error=str(exc)[:300])
        _revert_exam_on_failure(exam_id)
        raise
    finally:
        release_lock(lock_name, lock_token)
