"""Management command: siembra feedback sintético para validar el pipeline.

Motivo (opción 3 del flujo de trabajo):
  - Hoy no hay feedback real en la BD (0 registros), pero sí 200 exámenes
    con ``DistinctivenessResult``. Sin feedback, ``train_distinctiveness_bert.py``
    no puede entrenar y ``TestRealBertIntegration`` sigue saltándose.
  - Este comando genera feedback realista marcado con ``[DEMO-SEED]`` para
    que el equipo valide el pipeline end-to-end HOY.
  - Cuando lleguen datos reales de los examinadores, se ejecuta
    ``--clear`` y se reentrena con datos reales. El marcador garantiza que
    ``--clear`` NUNCA borre feedback real.

Distribución de feedback generada (realista para una OCPI):
  - Exámenes con ``is_lacking=True`` (genéricos/descriptivos):
      60% ACCEPT, 35% CORRECT, 5% REJECT
  - Exámenes con ``is_lacking=False`` (distintivos):
      85% ACCEPT, 15% CORRECT, 0-2% REJECT

Uso:
    # Ver qué haría sin escribir en la BD
    python manage.py seed_feedback_demo --dry-run

    # Sembrar 100 registros (default)
    python manage.py seed_feedback_demo

    # Sembrar 50
    python manage.py seed_feedback_demo --count 50

    # Re-sembrar aunque ya exista feedback DEMO
    python manage.py seed_feedback_demo --force

    # Borrar TODO el feedback sintético (no toca el real)
    python manage.py seed_feedback_demo --clear

    # Ver ayuda
    python manage.py seed_feedback_demo --help
"""

from __future__ import annotations

import random
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.distinctiveness.models import (
    DistinctivenessFeedback,
    DistinctivenessFeedbackType,
    DistinctivenessLevel,
    DistinctivenessResult,
)
from apps.distinctiveness.services import record_feedback
from apps.exams.models import Exam


# Marcador único que permite distinguir feedback sintético del real.
# ``--clear`` filtra por este prefijo y JAMÁS toca feedback real.
DEMO_MARKER = "[DEMO-SEED]"


class Command(BaseCommand):
    help = (
        "Siembra feedback sintético ([DEMO-SEED]) para validar el pipeline de "
        "entrenamiento. Uso: --dry-run, --count N, --force, --clear."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--count",
            type=int,
            default=100,
            help="Máximo de exámenes a sembrar (default: 100).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Muestra qué haría sin escribir en la BD.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Procede aunque ya exista feedback DEMO en la BD.",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Borra TODO el feedback sintético (marcado con [DEMO-SEED]).",
        )
        parser.add_argument(
            "--seed",
            type=int,
            default=42,
            help="Semilla del RNG para reproducibilidad (default: 42).",
        )

    # ------------------------------------------------------------------ entry

    def handle(self, *args: Any, **options: Any) -> None:
        if options["clear"]:
            self._handle_clear(options)
            return
        self._handle_seed(options)

    # ------------------------------------------------------------------ clear

    def _handle_clear(self, options: dict) -> None:
        """Borra únicamente el feedback marcado con [DEMO-SEED]."""
        qs = DistinctivenessFeedback.objects.filter(note__startswith=DEMO_MARKER)
        count = qs.count()

        if count == 0:
            self.stdout.write(self.style.WARNING("No hay feedback DEMO que borrar."))
            return

        if options["dry_run"]:
            self.stdout.write(f"[dry-run] Borraría {count} registros de feedback DEMO.")
            return

        deleted, _ = qs.delete()
        self.stdout.write(self.style.SUCCESS(f"Borrados {deleted} registros de feedback DEMO."))

    # ------------------------------------------------------------------- seed

    def _handle_seed(self, options: dict) -> None:
        # 1. ¿Ya hay feedback DEMO?
        existing_demo = DistinctivenessFeedback.objects.filter(note__startswith=DEMO_MARKER).count()
        if existing_demo > 0 and not options["force"]:
            self.stdout.write(
                self.style.WARNING(
                    f"Ya existen {existing_demo} registros de feedback DEMO. "
                    "Usa --force para añadir más, o --clear para borrarlos primero."
                )
            )
            return

        # 2. Seleccionar exámenes elegibles.
        #    - Con DistinctivenessResult (record_feedback lo exige).
        #    - SIN feedback previo (ni real ni sintético) → nunca duplica.
        eligible_qs = (
            Exam.objects.filter(distinctiveness__isnull=False)
            .exclude(distinctiveness_feedback__isnull=False)
            .select_related("distinctiveness", "applicant")
            .order_by("file_number")
        )
        total_eligible = eligible_qs.count()

        if total_eligible == 0:
            self.stdout.write(
                self.style.WARNING(
                    "No hay exámenes elegibles: todos los que tienen "
                    "DistinctivenessResult ya tienen feedback, o no hay "
                    "ninguno con análisis persistido. Ejecuta primero el "
                    "análisis (POST /api/v1/exams/{id}/analyses) o migra "
                    "exámenes existentes."
                )
            )
            return

        exams = list(eligible_qs[: options["count"]])
        self.stdout.write(
            f"Exámenes elegibles: {total_eligible}. "
            f"Se procesarán {len(exams)} (--count={options['count']})."
        )

        rng = random.Random(options["seed"])

        # 3. Generar y persistir (o simular si --dry-run).
        seeded = 0
        skipped = 0
        distribution: dict[str, int] = {
            DistinctivenessFeedbackType.ACCEPT: 0,
            DistinctivenessFeedbackType.CORRECT: 0,
            DistinctivenessFeedbackType.REJECT: 0,
        }

        for exam in exams:
            decision = self._pick_feedback(exam.distinctiveness, rng)
            feedback_type = decision["feedback_type"]

            if options["dry_run"]:
                self.stdout.write(
                    f"  [dry-run] {exam.file_number} "
                    f"({exam.trademark_name or '<sin nombre>'}): "
                    f"{feedback_type} "
                    f"({exam.distinctiveness.level} → {decision['corrected_level']})"
                )
                distribution[feedback_type] += 1
                seeded += 1
                continue

            try:
                with transaction.atomic():
                    record_feedback(
                        exam=exam,
                        examiner=None,  # feedback de sistema, no de usuario real
                        feedback_type=feedback_type,
                        corrected_level=decision["corrected_level"],
                        corrected_is_generic=decision["corrected_is_generic"],
                        corrected_is_descriptive=decision["corrected_is_descriptive"],
                        note=(
                            f"{DEMO_MARKER} Feedback sintético generado por "
                            f"seed_feedback_demo --seed={options['seed']}. "
                            "Borrar con: manage.py seed_feedback_demo --clear"
                        ),
                        model_version=f"demo-seed-v1",
                    )
                distribution[feedback_type] += 1
                seeded += 1
            except Exception as exc:  # noqa: BLE001
                skipped += 1
                self.stderr.write(f"  [skip] {exam.file_number}: {type(exc).__name__}: {exc}")

        # 4. Resumen.
        self.stdout.write("")
        if options["dry_run"]:
            self.stdout.write(
                self.style.WARNING(
                    f"[dry-run] Se habrían creado {seeded} registros (ninguno se escribió)."
                )
            )
        else:
            self.stdout.write(self.style.SUCCESS(f"Creados {seeded} registros de feedback DEMO."))
        if skipped:
            self.stdout.write(self.style.WARNING(f"Saltados por error: {skipped}."))
        self.stdout.write("Distribución por tipo:")
        for ftype, count in distribution.items():
            self.stdout.write(f"  {ftype}: {count}")

        if not options["dry_run"] and seeded > 0:
            self.stdout.write("")
            self.stdout.write(
                self.style.HTTP_INFO(
                    "Siguiente paso: python scripts/train_distinctiveness_bert.py --dry-run"
                )
            )

    # --------------------------------------------------------------- heurística

    def _pick_feedback(self, dist: DistinctivenessResult, rng: random.Random) -> dict[str, Any]:
        """Decide el tipo y la corrección del feedback sintético.

        Realismo de una OCPI:
          - Si el modelo acertó (is_lacking coherente), el examinador ACEPTA.
          - Si el modelo se quedó corto o se pasó, CORRIGE al nivel adyacente.
          - REJECT es raro: solo cuando el modelo falló de forma grosera.
        """
        current = dist.level
        is_lacking = dist.is_lacking

        # --- 1. Elegir tipo de feedback ---
        if is_lacking:
            # 60% ACCEPT, 35% CORRECT, 5% REJECT
            roll = rng.random()
            if roll < 0.60:
                feedback_type = DistinctivenessFeedbackType.ACCEPT
            elif roll < 0.95:
                feedback_type = DistinctivenessFeedbackType.CORRECT
            else:
                feedback_type = DistinctivenessFeedbackType.REJECT
        else:
            # 85% ACCEPT, 15% CORRECT, 0% REJECT (los distintivos rara vez
            # son rechazados por completo)
            roll = rng.random()
            if roll < 0.85:
                feedback_type = DistinctivenessFeedbackType.ACCEPT
            else:
                feedback_type = DistinctivenessFeedbackType.CORRECT

        # --- 2. Derivar corrected_* ---
        if feedback_type == DistinctivenessFeedbackType.ACCEPT:
            # full_clean() del modelo exige que corrected_* == predicted_*
            return {
                "feedback_type": feedback_type,
                "corrected_level": current,
                "corrected_is_generic": dist.is_generic,
                "corrected_is_descriptive": dist.is_descriptive,
            }

        if feedback_type == DistinctivenessFeedbackType.CORRECT:
            new_level = self._adjacent_level(current, rng)
        else:  # REJECT
            # El examinador rechaza la predicción por completo: la lleva al
            # extremo opuesto (NONE/LOW ↔ HIGH/MEDIUM).
            new_level = (
                DistinctivenessLevel.HIGH
                if current in (DistinctivenessLevel.NONE, DistinctivenessLevel.LOW)
                else DistinctivenessLevel.LOW
            )

        return {
            "feedback_type": feedback_type,
            "corrected_level": new_level,
            "corrected_is_generic": new_level == DistinctivenessLevel.NONE,
            "corrected_is_descriptive": new_level == DistinctivenessLevel.LOW,
        }

    @staticmethod
    def _adjacent_level(current: str, rng: random.Random) -> str:
        """Devuelve un nivel adyacente al actual (para CORRECT realista)."""
        adjacencies: dict[str, list[str]] = {
            DistinctivenessLevel.NONE: [
                DistinctivenessLevel.LOW,
                DistinctivenessLevel.MEDIUM,
            ],
            DistinctivenessLevel.LOW: [
                DistinctivenessLevel.MEDIUM,
                DistinctivenessLevel.NONE,
            ],
            DistinctivenessLevel.MEDIUM: [
                DistinctivenessLevel.LOW,
                DistinctivenessLevel.HIGH,
            ],
            DistinctivenessLevel.HIGH: [
                DistinctivenessLevel.MEDIUM,
            ],
        }
        return rng.choice(adjacencies.get(current, [DistinctivenessLevel.MEDIUM]))
