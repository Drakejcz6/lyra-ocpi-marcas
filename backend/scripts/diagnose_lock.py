"""Diagnóstico del bloqueo del dictamen (DRAFT_LOCKED).

Uso:
    python scripts/diagnose_lock.py <exam_id>

Imprime:
  - exam.status y si está en DRAFT_LOCKED_STATUSES
  - draft.is_frozen, draft.version, draft.generated_by
  - Historial de estados del examen (quién, cuándo, por qué)
  - Decisiones registradas (para distinguir bloqueo legítimo de bug)
"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import django  # noqa: E402
import os  # noqa: E402

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from apps.decisions.models import Decision  # noqa: E402
from apps.dictamen.models import DraftDictamen  # noqa: E402
from apps.exams.models import Exam  # noqa: E402


LOCKED_STATUSES = {"APPROVED", "REJECTED"}


def main(exam_id: str) -> int:
    try:
        exam = Exam.objects.get(pk=exam_id)
    except Exam.DoesNotExist:
        print(f"[ERROR] No existe examen con id={exam_id}")
        return 1

    print("=" * 70)
    print(f"Examen: {exam.file_number} - {exam.trademark_name or '(sin nombre)'}")
    print("=" * 70)

    # --- 1. Estado del examen ---
    print(f"\n[1] exam.status      : {exam.status}")
    print(f"    LOCKED_STATUSES  : {sorted(LOCKED_STATUSES)}")
    print(f"    ¿bloquea?        : {exam.status in LOCKED_STATUSES}")

    # --- 2. Estado del borrador ---
    draft = DraftDictamen.objects.filter(exam=exam).first()
    if draft is None:
        print("\n[2] No existe DraftDictamen para este examen.")
        print("    (la generación nunca llegó a crear uno)")
    else:
        print("\n[2] DraftDictamen:")
        print(f"    version         : {draft.version}")
        print(f"    is_frozen       : {draft.is_frozen}")
        print(f"    generated_by    : {draft.generated_by}")
        print(f"    recommendation  : {draft.recommendation}")
        print(f"    edited_by       : {draft.edited_by}")
        print(f"    edited_at       : {draft.edited_at}")

    # --- 3. Historial de estados ---
    print("\n[3] Historial de estados (ExamStatusEvent):")
    events = exam.status_events.order_by("timestamp")
    if not events.exists():
        print("    (sin eventos registrados)")
    for ev in events:
        print(
            f"    {ev.timestamp:%Y-%m-%d %H:%M:%S} | {ev.status:<15} | {ev.actor or '-':<20} | {ev.note or ''}"
        )

    # --- 4. Decisiones ---
    print("\n[4] Decisiones registradas (apps.decisions.Decision):")
    decisions = Decision.objects.filter(exam=exam)
    if not decisions.exists():
        print("    (sin decisiones)")
    for d in decisions:
        print(
            f"    {d.created_at:%Y-%m-%d %H:%M:%S} | {d.decision_type} | actor={getattr(d, 'actor_id', None)}"
        )

    # --- 5. Veredicto ---
    print("\n" + "=" * 70)
    print("[VEREDICTO]")
    if exam.status in LOCKED_STATUSES and not decisions.exists():
        print("  ⚠️  BUG: estado terminal SIN decisión registrada.")
        print("     Revisar quién llamó transition_status('APPROVED'|'REJECTED').")
    elif exam.status in LOCKED_STATUSES:
        print("  ✅ BLOQUEO LEGÍTIMO: el examen tiene decisión final.")
        print("     Para reabrir, usar el flujo administrativo (no existe aún).")
    elif draft and draft.is_frozen:
        print("  ⚠️  draft.is_frozen=True pero exam.status NO es terminal.")
        print("     Revisar freeze_draft_for_decision() en apps/decisions/services.py")
    else:
        print("  ✅ NO BLOQUEADO: el dictamen debería poder generarse/editase.")
    print("=" * 70)

    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python scripts/diagnose_lock.py <exam_id>")
        sys.exit(1)
    sys.exit(main(sys.argv[1]))
