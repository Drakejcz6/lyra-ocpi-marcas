"""Servicios de persistencia de la distintividad (consumidos por apps.exams.tasks).

Contiene dos operaciones:

- ``save_distinctiveness``: persiste la evaluación que devuelve el motor de IA,
  INCLUIDA la traza de decisión (``reasoning_steps``, ``criteria``,
  ``model_version``) que produce ``apps.ai_engine.distinctiveness_trace``.
- ``record_feedback``:      registra feedback del examinador para el ciclo de
                            aprendizaje activo (reentrenamiento de BETO).
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any

from apps.ai_engine.interfaces import (
    DistinctivenessResult as DistinctivenessEvaluation,  # alias: evita colisión con el modelo
)
from apps.distinctiveness.models import (
    DistinctivenessFeedback,
    DistinctivenessResult,
)

if TYPE_CHECKING:
    from apps.accounts.models import User
    from apps.exams.models import Exam


def _as_dict_list(items: Any) -> list[dict]:
    """Aplana ``list[ReasoningStep | DistinctivenessCriterion | dict]`` a JSON.

    La traza llega como dataclasses congeladas del motor (``ReasoningStep``,
    ``DistinctivenessCriterion``) o ya como dicts si el engine la serializó
    antes de devolverla. ``JSONField`` solo acepta JSON plano:
    ``dataclasses.asdict()`` hace la conversión.

    Tolerante a ``None``/vacío: engines rev 6 sin traza persisten ``[]`` y el
    frontend oculta la sección (compatibilidad hacia atrás).
    """
    out: list[dict] = []
    for item in items or []:
        if dataclasses.is_dataclass(item) and not isinstance(item, type):
            out.append(dataclasses.asdict(item))
        elif isinstance(item, dict):
            out.append(item)
        else:  # pragma: no cover — defensa ante tipos inesperados
            out.append({"value": str(item)})
    return out


def save_distinctiveness(
    exam: Exam,
    result: DistinctivenessEvaluation,
) -> DistinctivenessResult:
    """Persiste (update_or_create, idempotente) la evaluación de distintividad.

    Escala de ``confidence``: el motor emite 0-1 (``_clamp_confidence`` y caps
    ``AI_FUSION_DISAGREE_CAP``=0.80 / ``AI_LLM_SOLO_CONF_CAP``=0.90 en
    ``apps/distinctiveness/llm.py``); el modelo, el serializer y el frontend
    esperan 0-100. La conversión se hace AQUÍ, en la frontera de
    persistencia, para no tocar el pipeline de decisión ya verificado. Se
    acepta defensivamente una entrada ya en 0-100 (valor > 1) por si otro
    engine llegara a emitir esa escala.

    Traza de decisión (rev 7): el builder determinista
    ``apps.ai_engine.distinctiveness_trace.build_trace`` añade
    ``reasoning_steps`` / ``criteria`` / ``model_version`` a la dataclass
    ANTES de llegar aquí (respeta la traza si el engine ya la trajo). Si el
    engine es rev 6 y no emite traza, los campos persisten ``[]``/``""`` y el
    frontend oculta las secciones: ninguna línea de decisión en pantalla sin
    respaldo en el bundle persistido.

    Nota: re-ejecutar el análisis SOBRESCRIBE la traza (latest run wins, igual
    que el resto del bundle). El historial por corrida queda en
    ``ExamStatusEvent`` y en los snapshots de ``DistinctivenessFeedback``.
    """
    confidence_raw = float(result.confidence or 0)
    confidence_100 = confidence_raw * 100 if confidence_raw <= 1.0 else confidence_raw
    confidence_100 = round(max(0.0, min(100.0, confidence_100)), 2)
    instance, _ = DistinctivenessResult.objects.update_or_create(
        exam=exam,
        defaults={
            "level": result.level,
            "is_generic": result.is_generic,
            "is_descriptive": result.is_descriptive,
            "is_lacking": result.is_lacking,
            "confidence": confidence_100,
            "explanation": result.explanation or "",
            "normative_reference": result.normative_reference or "",
            "suggestions": list(result.suggestions or []),
            # --- Traza de decisión (rev 7) ---
            "reasoning_steps": _as_dict_list(getattr(result, "reasoning_steps", None)),
            "criteria": _as_dict_list(getattr(result, "criteria", None)),
            "model_version": str(getattr(result, "model_version", "") or ""),
        },
    )
    return instance


def record_feedback(
    *,
    exam: Exam,
    examiner: User | None,
    feedback_type: str,
    corrected_level: str,
    corrected_is_generic: bool,
    corrected_is_descriptive: bool,
    note: str = "",
    model_version: str = "",
) -> DistinctivenessFeedback:
    """Registra feedback del examinador, snapshot automático de la predicción.

    Requiere que el examen ya tenga una evaluación de distintividad persistida
    (``exam.distinctiveness``). Si no la tiene, lanza ``ValueError``: no se
    puede corregir una predicción que no existe.

    El snapshot (``predicted_*``) se toma del estado actual de
    ``exam.distinctiveness`` en el momento del feedback. ``corrected_*`` es la
    etiqueta del examinador y será el ground truth del reentrenamiento.
    """
    try:
        current = exam.distinctiveness
    except DistinctivenessResult.DoesNotExist:
        raise ValueError(
            f"El examen {exam.pk} no tiene evaluación de distintividad persistida; "
            "ejecute el análisis antes de registrar feedback."
        ) from None

    fb = DistinctivenessFeedback(
        exam=exam,
        examiner=examiner,
        feedback_type=feedback_type,
        predicted_level=current.level,
        predicted_is_generic=current.is_generic,
        predicted_is_descriptive=current.is_descriptive,
        corrected_level=corrected_level,
        corrected_is_generic=corrected_is_generic,
        corrected_is_descriptive=corrected_is_descriptive,
        model_version=model_version,
        note=note,
    )
    fb.full_clean()
    fb.save()
    return fb
