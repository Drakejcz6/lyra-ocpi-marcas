"""Diagnóstico completo del dictamen: bundle + generación.

Uso:
    python scripts/diagnose_draft.py <exam_id>

Hace:
  1. Verifica qué registros del análisis existen (Niza, Distinctiveness, Power, Interference).
  2. Intenta reconstruir el bundle, capturando la excepción exacta.
  3. Intenta generar el draft con el motor, capturando la excepción exacta.
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import django  # noqa: E402

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from apps.dictamen.services import build_bundle, generate_draft  # noqa: E402
from apps.distinctiveness.models import DistinctivenessResult  # noqa: E402
from apps.documents.models import PowerValidation  # noqa: E402
from apps.exams.models import Exam  # noqa: E402
from apps.interference.models import Interference  # noqa: E402
from apps.niza.models import NizaValidation  # noqa: E402


def main(exam_id: str) -> int:
    try:
        exam = Exam.objects.get(pk=exam_id)
    except Exam.DoesNotExist:
        print(f"[ERROR] No existe examen con id={exam_id}")
        return 1

    print("=" * 70)
    print(f"Examen: {exam.file_number} - {exam.trademark_name or '(sin nombre)'}")
    print(f"status: {exam.status}")
    print("=" * 70)

    # --- 1. Registros del análisis ---
    print("\n[1] Registros del análisis:")
    niza_count = NizaValidation.objects.filter(exam=exam).count()
    dist_count = DistinctivenessResult.objects.filter(exam=exam).count()
    power_count = PowerValidation.objects.filter(exam=exam).count()
    interf_count = Interference.objects.filter(exam=exam).count()

    print(f"    NizaValidation       : {niza_count} {'✅' if niza_count else '❌ FALTA'}")
    print(f"    DistinctivenessResult: {dist_count} {'✅' if dist_count else '❌ FALTA'}")
    print(f"    PowerValidation      : {power_count} {'✅' if power_count else '❌ FALTA'}")
    print(f"    Interference         : {interf_count} (puede ser 0, es opcional)")

    if not (niza_count and dist_count and power_count):
        print("\n[VEREDICTO] El análisis está INCOMPLETO.")
        print("  build_bundle lanzará ANALYSIS_INCOMPLETE.")
        print("  Solución: ejecutar el análisis (POST /exams/{id}/analyses) primero.")
        return 0

    # --- 2. Reconstruir el bundle ---
    print("\n[2] build_bundle(exam)…")
    try:
        bundle = build_bundle(exam)
        print("    ✅ Bundle reconstruido:")
        print(f"       interferences : {len(bundle.interferences.items)} items")
        print(f"       niza          : {len(bundle.niza.items)} items")
        print(f"       distinctiveness: {bundle.distinctiveness.level}")
        print(f"       power issues  : {len(bundle.power.issues)}")
    except Exception as exc:  # noqa: BLE001
        print(f"    ❌ FALLÓ: {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 1

    # --- 3. Generar el draft ---
    print("\n[3] generate_draft(exam, user=None)…")
    try:
        draft = generate_draft(exam, user=None, request=None)
        print("    ✅ Draft generado:")
        print(f"       version        : {draft.version}")
        print(f"       recommendation : {draft.recommendation}")
        print(f"       generated_by   : {draft.generated_by}")
        print(f"       confidence     : {draft.confidence}")
    except Exception as exc:  # noqa: BLE001
        print(f"    ❌ FALLÓ: {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 1

    print("\n" + "=" * 70)
    print("✅ Todo OK. El dictamen se generó correctamente.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python scripts/diagnose_draft.py <exam_id>")
        sys.exit(1)
    sys.exit(main(sys.argv[1]))
