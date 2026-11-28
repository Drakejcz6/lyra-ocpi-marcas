"""Diagnóstico rápido del pipeline de IA.

Uso:
    cd backend/            # donde está manage.py
    python manage.py shell < diagnose_pipeline.py

Qué hace:
  1. Carga el examen.
  2. TEST 1: ¿analyze_interferences muta ctx?      (detecta dependencia oculta)
  3. TEST 2: ¿get_ai_engine() tiene estado interno? (detecta singleton stateful)
  4. TEST 3: ¿validate_niza funciona con ctx virgen? (detecta dependencia real)
  5. TEST 4: mide el tiempo de cada etapa read-only.
  6. Reporte: cuello de botella + estimación paralela.

⚠️  run_power_validation ESCRIBE en BD (crea PowerValidation). Por defecto NO
    se ejecuta. Si lo quieres medir, cambia SKIP_POWER=False y usa un examen
    de PRUEBA, nunca uno real.
"""

import copy
import time
import traceback

# ============================================================================
# CONFIGURACIÓN — cambia solo estas dos líneas
# ============================================================================
EXAM_ID = "96eae2fc-0325-4aca-a9f9-49204c9699bc"
SKIP_POWER = True   # False solo con examen de prueba (escribe en BD)
# ============================================================================


def _hr(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def _safe_deepcopy(obj):
    try:
        return copy.deepcopy(obj)
    except Exception:
        print("  (aviso: deepcopy de ctx falló; se compara por identidad)")
        return None


def main():
    # Import diferido: el script corre dentro del shell, con Django cargado.
    from apps.ai_engine.registry import get_ai_engine
    from apps.exams.models import Exam
    from apps.exams.services import build_engine_context

    _hr(f"Cargando examen {EXAM_ID}")
    try:
        exam = (
            Exam.objects.select_related("applicant", "representative")
            .prefetch_related("products")
            .get(pk=EXAM_ID)
        )
    except Exam.DoesNotExist:
        print(f"  ✗ No existe el examen {EXAM_ID}. Abortando.")
        return
    print(f"  file_number:      {exam.file_number}")
    print(f"  trademark_name:   {exam.trademark_name}")
    print(f"  status:           {exam.status}")
    print(f"  productos:        {exam.products.count()}")
    print(f"  sign_image:       {bool(exam.sign_image)}")

    ctx = build_engine_context(exam)
    print(f"  ctx.products:     {len(ctx.products)}")
    print(f"  ctx.niza_class:   {ctx.niza_class}")

    engine = get_ai_engine()
    timings = {}

    # ========================================================================
    _hr("TEST 1 — ¿analyze_interferences muta ctx?")
    # ========================================================================
    ctx_before = _safe_deepcopy(ctx)
    t = time.perf_counter()
    try:
        r_int = engine.analyze_interferences(ctx)
        timings["analyze_interferences"] = time.perf_counter() - t
        print(f"  ✓ OK en {timings['analyze_interferences']:.2f}s "
              f"({len(r_int.items)} interferencias)")
    except Exception:
        traceback.print_exc()
        r_int = None

    if r_int is not None and ctx_before is not None:
        if ctx == ctx_before:
            print("  ctx NO mutado  -> la dependencia NO viene de mutar ctx")
        else:
            print("  ⚠️  ctx MUTADO -> la dependencia viene de aquí")
            print(f"     antes:   {ctx_before}")
            print(f"     después: {ctx}")

    # ========================================================================
    _hr("TEST 2 — ¿get_ai_engine() tiene estado interno?")
    # ========================================================================
    try:
        state = {k: type(v).__name__ for k, v in engine.__dict__.items()}
        print(f"  engine.__dict__: {state}")
        mutable = {"dict", "list", "set", "bytearray"}
        suspicious = {k: v for k, v in state.items() if v in mutable}
        if suspicious:
            print(f"  ⚠️  estado mutable: {suspicious}")
            print("     Si el engine se reutiliza entre jobs, hay riesgo de "
                  "contaminación silenciosa.")
        else:
            print("  ✓ sin estado mutable evidente")
    except Exception:
        traceback.print_exc()

    # ========================================================================
    _hr("TEST 3 — ¿validate_niza funciona con ctx virgen?")
    # ========================================================================
    ctx2 = build_engine_context(exam)
    t = time.perf_counter()
    try:
        r = engine.validate_niza(ctx2)
        timings["validate_niza"] = time.perf_counter() - t
        print(f"  ✓ OK en {timings['validate_niza']:.2f}s -> INDEPENDIENTE "
              f"de interferencias")
        print(f"  overall_confidence: {getattr(r, 'overall_confidence', '?')}")
    except Exception as e:
        print(f"  ✗ FALLÓ en {time.perf_counter() - t:.2f}s -> DEPENDIENTE "
              f"de interferencias")
        print(f"  {type(e).__name__}: {e}")

    # ========================================================================
    _hr("TEST 4 — tiempo de evaluate_distinctiveness")
    # ========================================================================
    ctx3 = build_engine_context(exam)
    t = time.perf_counter()
    try:
        engine.evaluate_distinctiveness(ctx3)
        timings["evaluate_distinctiveness"] = time.perf_counter() - t
        print(f"  ✓ {timings['evaluate_distinctiveness']:.2f}s")
    except Exception:
        traceback.print_exc()

    # ========================================================================
    _hr("TEST 5 — run_power_validation (opcional)")
    # ========================================================================
    if SKIP_POWER:
        print("  OMITIDO (SKIP_POWER=True).")
        print("  Para medirlo: SKIP_POWER=False (⚠️ escribe en BD).")
    else:
        from apps.documents.services import run_power_validation
        ctx4 = build_engine_context(exam)
        t = time.perf_counter()
        try:
            run_power_validation(exam, engine, ctx4)
            timings["run_power_validation"] = time.perf_counter() - t
            print(f"  ✓ {timings['run_power_validation']:.2f}s")
            print("  ⚠️  se creó un PowerValidation; limpia el examen de prueba.")
        except Exception:
            traceback.print_exc()

    # ========================================================================
    _hr("REPORTE")
    # ========================================================================
    if not timings:
        print("  Sin mediciones.")
        return

    for k, v in sorted(timings.items(), key=lambda kv: -kv[1]):
        print(f"  {k:<30} {v:>8.2f}s")

    total = sum(timings.values())
    slow = max(timings.items(), key=lambda kv: kv[1])
    print(f"\n  TOTAL secuencial: {total:.2f}s")
    print(f"  CUELLO:           {slow[0]} "
          f"({slow[1]:.2f}s, {slow[1]/total*100:.0f}%)")

    read_only = [k for k in timings if k != "run_power_validation"]
    if read_only:
        parallel_est = max(timings[k] for k in read_only)
        if "run_power_validation" in timings:
            parallel_est += timings["run_power_validation"]
        print(f"\n  Si paralelizas las read-only: ~{parallel_est:.2f}s "
              f"(antes {total:.2f}s)")

    print("\n✅ Diagnóstico completo.")


main()