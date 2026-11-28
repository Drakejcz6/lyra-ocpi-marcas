#!/usr/bin/env python
"""Benchmark end-to-end del análisis de IA de un expediente OCPI.

Mide el trabajo real de ``apps.exams.tasks.run_analysis`` en modo eager
(in-process, sin Celery ni worker real). Captura:

    - los milestones internos (logs ``[analysis <id>] <label>: <Xs>``),
    - cada llamada a ``update_job(progress=..., stage=...)`` que ve la UI,
    - la tabla de duración por etapa,
    - el ratio cold vs warm (para diagnosticar cold start),
    - los gaps > 20s entre updates de progreso ("etapas silenciosas").

Uso:
    python scripts/bench_analisis.py A/A/1/1792632
    python scripts/bench_analisis.py A/A/1/1792632 --repeat 3
    python scripts/bench_analisis.py A/A/1/1792632 --repeat 5 --json > bench.json
    python scripts/bench_analisis.py A/A/1/1792632 --repeat 3 --clear-cache
    DJANGO_SETTINGS_MODULE=config.settings.prod python scripts/bench_analisis.py ...

Notas:
    - Escribe en BD (save_niza, save_interferences, save_distinctiveness,
      AuditEvent...). Usa staging o backup antes de correr contra una BD real.
    - No mide overhead HTTP ni de Celery (encolado/polling). Para eso, otro bench.
    - El bootstrap lee ``.env``, auto-detecta ``DJANGO_SETTINGS_MODULE`` desde
      ``manage.py`` y valida el registry de apps antes de importar nada del
      proyecto. Falla con mensaje útil si el settings cargado no incluye
      ``apps.exams``/``apps.audit``/``apps.ai_engine`` (el clásico error de
      cargar ``config.settings`` en vez de ``config.settings.dev|prod``).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# =============================================================================
# Bootstrap Django — respeta manage.py + .env + falla con mensaje útil
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# 1) Cargar .env si existe (mismo archivo que usa config/settings/base.py)
try:
    from dotenv import load_dotenv  # type: ignore[import-not-found]

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass  # sin python-dotenv: el usuario pasa la env var explícitamente

# 2) Auto-detectar DJANGO_SETTINGS_MODULE desde manage.py si no está en env
if "DJANGO_SETTINGS_MODULE" not in os.environ:
    manage_py = PROJECT_ROOT / "manage.py"
    _detected: str | None = None
    if manage_py.exists():
        _match = re.search(
            r'setdefault\(\s*["\']DJANGO_SETTINGS_MODULE["\']\s*,\s*["\']([^"\']+)["\']',
            manage_py.read_text(encoding="utf-8"),
        )
        _detected = _match.group(1) if _match else None
    # Último recurso: el patrón del repo. NUNCA ``config.settings`` (paquete vacío).
    os.environ["DJANGO_SETTINGS_MODULE"] = _detected or "config.settings.dev"

import django  # noqa: E402

django.setup()

# 3) Validar el registry ANTES de importar apps: falla con mensaje, no RuntimeError
from django.apps import apps as django_apps  # noqa: E402
from django.conf import settings  # noqa: E402

REQUIRED_APPS = {
    "apps.exams",
    "apps.audit",
    "apps.ai_engine",
    "apps.niza",
    "apps.interference",
    "apps.distinctiveness",
    "apps.documents",
}
_registered = {cfg.name for cfg in django_apps.get_app_configs()}
_missing = REQUIRED_APPS - _registered
if _missing:
    print(
        f"\n🔴 ERROR de configuración:\n"
        f"   SETTINGS_MODULE cargado: {settings.SETTINGS_MODULE}\n"
        f"   Apps requeridas ausentes: {sorted(_missing)}\n"
        f"   Apps registradas ({len(_registered)}): {sorted(_registered)}\n\n"
        f"   ¿Cargaste 'config.settings' (paquete) en vez de 'config.settings.dev'\n"
        f"   o 'config.settings.prod'? Usa el mismo que manage.py, por ejemplo:\n"
        f"     DJANGO_SETTINGS_MODULE=config.settings.dev python "
        f"{Path(sys.argv[0]).name} ...\n",
        file=sys.stderr,
    )
    raise SystemExit(2)

from apps.exams import tasks as tasks_module  # noqa: E402
from apps.exams.models import Exam  # noqa: E402

# =============================================================================
# Patch de locks: bench no debe depender de Redis ni del candado lógico
# =============================================================================

_original_acquire_lock = tasks_module.acquire_lock
_original_release_lock = tasks_module.release_lock


def _fake_acquire_lock(name: str, ttl: int) -> str:  # noqa: ARG001
    return f"bench-{uuid.uuid4().hex[:16]}"


def _fake_release_lock(name: str, token: str | None) -> None:  # noqa: ARG001
    return None


tasks_module.acquire_lock = _fake_acquire_lock  # type: ignore[assignment]
tasks_module.release_lock = _fake_release_lock  # type: ignore[assignment]

# =============================================================================
# Captura de logs `[analysis <id>] <label>: <Xs>`
# =============================================================================


class _AnalysisLogCapture(logging.Handler):
    """Captura solo los logs ``[analysis ...]`` emitidos por ``run_analysis``."""

    def __init__(self, t0: float) -> None:
        super().__init__(level=logging.INFO)
        self.t0 = t0
        self.events: list[dict[str, Any]] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage()
        except Exception:  # noqa: BLE001
            return
        if "[analysis" not in msg:
            return
        self.events.append(
            {
                "ts": round(record.created - self.t0, 3),
                "level": record.levelname,
                "msg": msg,
            }
        )


# =============================================================================
# Captura de ``update_job(progress=..., stage=...)`` — lo que ve la UI
# =============================================================================


@dataclass
class _ProgressSpy:
    t0: float
    updates: list[dict[str, Any]] = field(default_factory=list)
    _original: Any = None

    def install(self) -> None:
        self._original = tasks_module.update_job
        spy = self

        def _patched(job_id: str, **kwargs: Any) -> Any:
            if "progress" in kwargs or "stage" in kwargs or "status" in kwargs:
                spy.updates.append(
                    {
                        "ts": round(time.perf_counter() - spy.t0, 3),
                        "progress": kwargs.get("progress"),
                        "stage": kwargs.get("stage"),
                        "status": kwargs.get("status"),
                    }
                )
            return spy._original(job_id, **kwargs)

        tasks_module.update_job = _patched  # type: ignore[assignment]

    def uninstall(self) -> None:
        if self._original is not None:
            tasks_module.update_job = self._original  # type: ignore[assignment]


# =============================================================================
# Helpers
# =============================================================================


def _find_exam(identifier: str) -> Exam:
    """Acepta ``file_number`` (``A/A/1/1792632``) o UUID del ``pk``."""
    try:
        uuid.UUID(identifier)
        return Exam.objects.select_related("applicant", "representative").get(pk=identifier)
    except (ValueError, Exam.DoesNotExist):
        return Exam.objects.select_related("applicant", "representative").get(
            file_number=identifier
        )


def _clear_task_caches() -> None:
    """Vacía los ``@lru_cache`` para simular cold start real.

    - ``_load_glossary_cached`` y ``_load_reference_trademarks_cached`` en
      ``apps.exams.tasks`` (verificado en el código).
    - ``get_ai_engine`` en ``apps.ai_engine.registry``: si está decorado con
      ``@lru_cache``, también se vacía. Si no lo está, no pasa nada.
    """
    for name in ("_load_glossary_cached", "_load_reference_trademarks_cached"):
        fn = getattr(tasks_module, name, None)
        if callable(getattr(fn, "cache_clear", None)):
            fn.cache_clear()

    try:
        from apps.ai_engine.registry import get_ai_engine

        if callable(getattr(get_ai_engine, "cache_clear", None)):
            get_ai_engine.cache_clear()
    except (ImportError, AttributeError):
        pass


# =============================================================================
# Ejecución de una corrida
# =============================================================================


def _run_once(
    exam_id: str,
    *,
    clear_cache: bool,
    verbose: bool,
) -> dict[str, Any]:
    if clear_cache:
        _clear_task_caches()

    t0 = time.perf_counter()
    job_id = f"bench-{uuid.uuid4().hex[:12]}"
    lock_token = f"bench-{uuid.uuid4().hex[:16]}"  # valor no nulo: evita acquire real

    capture = _AnalysisLogCapture(t0)
    task_logger = logging.getLogger("ocpi.exams")
    task_logger.addHandler(capture)
    prev_level = task_logger.level
    task_logger.setLevel(logging.INFO)

    spy = _ProgressSpy(t0=t0)
    spy.install()

    error: str | None = None
    try:
        # .apply() corre eager, in-process. Excepciones se propagan con throw=True.
        tasks_module.run_analysis.apply(
            args=[exam_id, job_id, lock_token],
            throw=True,
        )
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
        if verbose:
            traceback.print_exc()
    finally:
        task_logger.removeHandler(capture)
        task_logger.setLevel(prev_level)
        spy.uninstall()

    return {
        "total_s": round(time.perf_counter() - t0, 3),
        "error": error,
        "log_events": capture.events,
        "progress_updates": spy.updates,
    }


# =============================================================================
# Parseo de milestones (``<label>: <Xs>`` → duración por etapa)
# =============================================================================


_MILESTONE_RE = re.compile(r"\[analysis [^\]]+\]\s+(?P<label>.+?):\s+(?P<elapsed>\d+\.\d+)s\s*$")


def _parse_milestones(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``_timed`` loguea tiempo ACUMULADO; duración = ``elapsed[i] - elapsed[i-1]``."""
    parsed: list[dict[str, Any]] = []
    prev_elapsed = 0.0
    for ev in events:
        m = _MILESTONE_RE.search(ev["msg"])
        if not m:
            continue
        elapsed = float(m.group("elapsed"))
        parsed.append(
            {
                "label": m.group("label"),
                "elapsed_s": elapsed,
                "duration_s": round(elapsed - prev_elapsed, 3),
            }
        )
        prev_elapsed = elapsed
    return parsed


# =============================================================================
# Reporte
# =============================================================================


def _print_run(idx: int, total_runs: int, run: dict[str, Any]) -> None:
    print(f"\n{'=' * 70}")
    print(f"  RUN {idx}/{total_runs}  —  total: {run['total_s']:.3f}s")
    if run["error"]:
        print(f"  ⚠️  ERROR: {run['error']}")
    print(f"{'=' * 70}")

    milestones = _parse_milestones(run["log_events"])
    if milestones:
        print(f"\n  {'etapa':<48} {'inicio':>8} {'dur':>8}")
        print(f"  {'-' * 66}")
        for m in milestones:
            if m["label"] == "TOTAL":
                continue
            inicio = m["elapsed_s"] - m["duration_s"]
            print(f"  {m['label'][:48]:<48} {inicio:>7.2f}s {m['duration_s']:>7.2f}s")

    if run["progress_updates"]:
        print("\n  Progreso reportado a la UI (update_job):")
        print(f"  {'t':>8}  {'%':>4}  stage")
        print(f"  {'-' * 60}")
        for u in run["progress_updates"]:
            pct = u["progress"] if u["progress"] is not None else "—"
            stage = u["stage"] or u["status"] or ""
            print(f"  {u['ts']:>7.2f}s  {str(pct):>4}  {stage}")

        # Detector de "etapas silenciosas": gaps > 20s entre updates
        print("\n  Etapas silenciosas (gap > 20s entre updates de progreso):")
        updates = [u for u in run["progress_updates"] if u["progress"] is not None]
        gaps_found = False
        for a, b in zip(updates, updates[1:]):
            gap = b["ts"] - a["ts"]
            if gap > 20:
                gaps_found = True
                print(
                    f"    ⚠️  {a['progress']}% → {b['progress']}%  "
                    f"({gap:.1f}s sin mover el %, stage '{a['stage']}')"
                )
        if not gaps_found:
            print("    (ninguna)")


def _print_summary(runs: list[dict[str, Any]]) -> None:
    print(f"\n{'=' * 70}")
    print("  RESUMEN COLD vs WARM")
    print(f"{'=' * 70}")
    if not runs:
        return
    cold = runs[0]["total_s"]
    print(f"  Run 1 (cold)    : {cold:>8.3f}s  ← paga carga de catálogos + engine")
    if len(runs) > 1:
        warm = [r["total_s"] for r in runs[1:]]
        avg_warm = sum(warm) / len(warm)
        print(f"  Runs 2..N (warm): {avg_warm:>8.3f}s (media de {len(warm)} corridas)")
        ratio = cold / avg_warm if avg_warm else 0
        print(f"  Cold / Warm     : {ratio:>8.2f}x")
        if ratio >= 2.0:
            print(
                "\n  🔴 HIPÓTESIS CONFIRMADA: coste dominante = COLD START.\n"
                "     En web, cada worker de Celery paga ~%.1fs la primera vez.\n"
                "     Mitigación: --preload, --max-tasks-per-child alto, o calentar\n"
                "     el modelo en el arranque del worker." % cold
            )
        else:
            print(
                "\n  🟢 Cold y warm son similares: el coste es el TRABAJO, no el arranque.\n"
                "     Optimiza la etapa más lenta de la tabla de arriba."
            )

    print(f"\n  Settings   : {settings.SETTINGS_MODULE}")
    print(f"  Engine     : {getattr(settings, 'AI_ENGINE_CLASS', '<no definido>')}")
    print(f"  ML path    : {getattr(settings, 'ML_MODEL_PATH', '<no definido>')}")
    print(f"  Celery eager: {getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', '<no definido>')}")
    print(
        "\n  Siguiente paso: si cold/warm confirma la hipótesis, medir dentro del\n"
        "  contenedor web con:\n"
        "    docker exec -it <web> python scripts/bench_analisis.py <id> --repeat 3\n"
    )


# =============================================================================
# Main
# =============================================================================


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("identifier", help="file_number (A/A/1/1792632) o UUID del pk")
    p.add_argument("--repeat", type=int, default=1, help="Número de corridas (cold + warm)")
    p.add_argument(
        "--clear-cache",
        action="store_true",
        help="Vacía @lru_cache de catálogos ANTES de cada corrida (cold real cada vez)",
    )
    p.add_argument(
        "--pre-warm",
        action="store_true",
        help=(
            "Llama a get_ai_engine().warmup() ANTES de la primera corrida "
            "(simula worker_ready del worker real). El timer de las corridas "
            "empieza DESPUÉS del warmup: mide lo que ve el usuario con worker caliente."
        ),
    )
    p.add_argument("--json", action="store_true", help="Salida JSON en lugar de tabla")
    p.add_argument("--quiet", action="store_true", help="Silencia logs de Django")
    p.add_argument("--verbose", action="store_true", help="Traceback completo en errores")
    args = p.parse_args()

    if args.quiet:
        logging.getLogger("django").setLevel(logging.ERROR)
        logging.getLogger("ocpi").setLevel(logging.WARNING)

    print(f"Settings : {settings.SETTINGS_MODULE}")
    print(f"Engine   : {getattr(settings, 'AI_ENGINE_CLASS', '<no definido>')}")
    print(f"ML path  : {getattr(settings, 'ML_MODEL_PATH', '<no definido>')}")
    print(f"Celery eager: {getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', '<no definido>')}")

    # --- Pre-warm: simula worker_ready del worker de Celery ---
    if args.pre_warm:
        from apps.ai_engine.registry import get_ai_engine

        print("\n🔧 Pre-warm: simulando worker_ready (get_ai_engine().warmup())…")
        t_pw = time.perf_counter()
        engine = get_ai_engine()
        warmup = getattr(engine, "warmup", None)
        if callable(warmup):
            warmup()
            print(f"✅ Pre-warm listo en {time.perf_counter() - t_pw:.2f}s")
            print("   (esto es lo que el worker paga en el boot; NO lo ve el usuario)")
        else:
            print(f"⚠️  El motor {type(engine).__name__} no expone warmup(); sin pre-warm.")

    try:
        exam = _find_exam(args.identifier)
    except Exam.DoesNotExist:
        print(f"\n🔴 No existe examen con identificador {args.identifier!r}.", file=sys.stderr)
        return 1
    except Exam.MultipleObjectsReturned:
        print(f"\n🔴 Más de un examen con identificador {args.identifier!r}.", file=sys.stderr)
        return 1

    print(f"\nBenchmark sobre exam pk={exam.pk} file_number={exam.file_number!r}")

    runs: list[dict[str, Any]] = []
    for i in range(1, args.repeat + 1):
        # Con --pre-warm, el engine YA está caliente: todas las corridas son
        # warm. Sin --pre-warm, la primera es cold (--clear-cache o i==1).
        if args.pre_warm:
            clear = args.clear_cache  # solo si el usuario lo pide explícitamente
        else:
            clear = args.clear_cache or i == 1
        run = _run_once(
            str(exam.pk),
            clear_cache=clear,
            verbose=args.verbose,
        )
        runs.append(run)
        if not args.json:
            _print_run(i, args.repeat, run)

    if args.json:
        print(json.dumps(runs, indent=2, ensure_ascii=False, default=str))
    else:
        _print_summary(runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
