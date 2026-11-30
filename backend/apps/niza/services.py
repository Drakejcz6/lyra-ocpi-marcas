"""Servicios de persistencia de la validación de Niza (consumidos por apps.exams.tasks)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.db.models import Max

from apps.ai_engine.interfaces import NizaValidationResult
from apps.niza.models import (
    NiceEdition,
    NiceTerm,
    NizaValidation,
    NizaValidationItem,
    NizaValidationStatus,
)
from apps.niza.normalization import normalize_term, split_niza_description

if TYPE_CHECKING:
    from apps.exams.models import Exam


# ─────────────────────────────────────────────────────────────────────────────
# Nota de validez por clase (Cuba: Decreto-Ley 203/2000)
# ─────────────────────────────────────────────────────────────────────────────


def niza_class_validity_note(niza_class: int) -> str:
    """Nota explicativa cuando el término es VÁLIDO en una clase >45.

    Cuba, bajo el Decreto-Ley 203/2000, mantiene clases adicionales (46+)
    para expedientes históricos registrados antes de la adopción plena del
    Arreglo de Niza. Los términos en esas clases son VÁLIDOS y no deben
    marcarse como error. Para 1-45 devuelve "" (no contamina la UI).

    Función PÚBLICA: la importa `apps.ai_engine.real` (motor real) para
    enriquecer la `observation` de los `NizaItemResult` válidos en clase >45.
    Por eso NO lleva guión bajo (una función que se importa entre apps no
    debe ser privada).

    Uso:
        >>> niza_class_validity_note(30)
        ''
        >>> niza_class_validity_note(46)
        'Término oficial en clase 46. Cuba (Decreto-Ley 203/2000) mantiene...'
    """
    if niza_class > 45:
        return (
            f"Término oficial en clase {niza_class}. Cuba (Decreto-Ley 203/2000) "
            f"mantiene clases adicionales a la Clasificación de Niza (1–45) para "
            f"expedientes históricos; la clase {niza_class} es válida y no "
            f"requiere corrección."
        )
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# Persistencia de un resultado de IA (contrato existente)
# ─────────────────────────────────────────────────────────────────────────────


def save_niza_validation(
    exam: "Exam",
    result: NizaValidationResult,
    *,
    edition: NiceEdition | None = None,
    model_name: str = "",
    prompt_version: str = "",
) -> NizaValidation:
    """Crea una NUEVA corrida (run_number++) y persiste los ítems como filas.

    - Nunca sobreescribe corridas anteriores: el dictamen es auditable.
    - Serializa las escrituras por examen con `select_for_update` para que
      dos workers de Celery no calculen el mismo `run_number`.
    - Normaliza `overall_confidence` y `confidence` a 0.0–1.0.
    """
    if edition is None:
        edition = NiceEdition.objects.filter(is_current=True).first()
        if edition is None:
            raise RuntimeError(
                "No hay edición de Niza vigente. Ejecuta la migración 0003 o "
                "marca una `NiceEdition.is_current=True` antes de validar."
            )

    items_data = [
        {
            "term": item.term,
            "current_class": item.current_class,
            "suggested_class": item.suggested_class,
            "confidence": _normalize_confidence(item.confidence),
            "is_valid": item.is_valid,
            "observation": item.observation or "",
        }
        for item in result.items
    ]

    with transaction.atomic():
        from apps.exams.models import Exam as ExamModel

        ExamModel.objects.select_for_update().get(pk=exam.pk)

        last_run = (
            NizaValidation.objects.filter(exam=exam).aggregate(Max("run_number"))["run_number__max"]
            or 0
        )

        validation = NizaValidation.objects.create(
            exam=exam,
            edition=edition,
            run_number=last_run + 1,
            status=NizaValidationStatus.AI_COMPLETED,
            overall_confidence=_normalize_confidence(result.overall_confidence),
            summary=result.summary or "",
            model_name=model_name,
            prompt_version=prompt_version,
        )

        NizaValidationItem.objects.bulk_create(
            [NizaValidationItem(validation=validation, **data) for data in items_data],
            batch_size=500,
        )

    return validation


def _normalize_confidence(value: Any) -> float:
    """Normaliza 0–1 o 0–100 a 0.0–1.0, recortando fuera de rango."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    if v > 1.0:
        v = v / 100.0
    return max(0.0, min(1.0, v))


# ─────────────────────────────────────────────────────────────────────────────
# Validación contra el catálogo de Niza (determinista, sin IA)
# ─────────────────────────────────────────────────────────────────────────────


def _build_catalog(edition: NiceEdition) -> dict[str, list[int]]:
    """Un solo query. Devuelve {term_normalized: [class_numbers]}.

    Para ~15K términos por edición, el dict ocupa pocos MB y permite
    validar todos los exámenes en memoria sin más queries.
    """
    catalog: dict[str, list[int]] = {}
    for term_norm, class_num in NiceTerm.objects.filter(edition=edition).values_list(
        "term_normalized", "nice_class__number"
    ):
        catalog.setdefault(term_norm, []).append(class_num)
    return catalog


def _validate_single_term(
    normalized: str,
    declared_class: int,
    catalog: dict[str, list[int]],
) -> dict:
    """Evalúa un término normalizado contra el catálogo. Sin queries.

    Si el término es VÁLIDO en una clase >45 (Cuba), la observación incluye
    la nota explicativa del Decreto-Ley 203/2000 (``niza_class_validity_note``).
    """
    classes = catalog.get(normalized)

    if classes:
        if declared_class in classes:
            return {
                "suggested_class": declared_class,
                "match_type": NizaValidationItem.MatchType.EXACT,
                "confidence": 1.0,
                "is_valid": True,
                "observation": niza_class_validity_note(declared_class),
            }
        suggested = min(classes)
        others = ", ".join(str(c) for c in sorted(classes))
        return {
            "suggested_class": suggested,
            "match_type": NizaValidationItem.MatchType.EXACT,
            "confidence": 0.9,
            "is_valid": False,
            "observation": (
                f"Término oficial de Niza, pero en clase(s) {others}; no en la {declared_class}."
            ),
        }

    return {
        "suggested_class": None,
        "match_type": NizaValidationItem.MatchType.NONE,
        "confidence": 0.0,
        "is_valid": False,
        "observation": "Término no encontrado en la clasificación oficial de Niza.",
    }


def validate_exam_against_catalog(
    exam: "Exam",
    edition: NiceEdition | None = None,
) -> list[dict]:
    """Valida todos los términos de un examen contra la clasificación de Niza.

    Devuelve una lista de dicts con la forma de `NizaValidationItem` (sin
    `validation`, que se asigna al persistir). El `term` es el subtermo
    individual (ya dividido por ';' y ','), no la descripción completa.

    Importante: el caller debe hacer `prefetch_related("products")` para
    evitar N+1.
    """
    if edition is None:
        edition = NiceEdition.objects.filter(is_current=True).first()
        if edition is None:
            raise RuntimeError(
                "No hay edición de Niza vigente. Ejecuta `load_niza_classification` primero."
            )

    catalog = _build_catalog(edition)
    items: list[dict] = []

    for product in exam.products.all():
        subterms = split_niza_description(product.term)
        for term in subterms:
            normalized = normalize_term(term)
            if not normalized:
                continue
            result = _validate_single_term(normalized, product.niza_class, catalog)
            items.append(
                {
                    "exam_product": product,
                    "term": term,
                    "current_class": product.niza_class,
                    "suggested_class": result["suggested_class"],
                    "match_type": result["match_type"],
                    "confidence": result["confidence"],
                    "is_valid": result["is_valid"],
                    "observation": result["observation"],
                }
            )

    return items


def save_catalog_validation(
    exam: "Exam",
    edition: NiceEdition | None = None,
) -> NizaValidation:
    """Valida y persiste el resultado como una nueva corrida de NizaValidation.

    - Crea N corridas por examen (versionado, no sobreescribe).
    - Cada subtermo genera un NizaValidationItem.
    - El status inicial es `AI_COMPLETED` (listo para revisión humana).
    """
    from apps.exams.models import Exam as ExamModel

    if edition is None:
        edition = NiceEdition.objects.filter(is_current=True).first()
        if edition is None:
            raise RuntimeError("No hay edición de Niza vigente.")

    items_data = validate_exam_against_catalog(exam, edition)

    total = len(items_data)
    if total:
        overall = sum(i["confidence"] for i in items_data) / total
        valid_count = sum(1 for i in items_data if i["is_valid"])
        summary = (
            f"{valid_count}/{total} términos correctos según Niza "
            f"{edition.year} (catálogo determinista)."
        )
    else:
        overall = 0.0
        summary = "El examen no tiene productos/términos que validar."

    with transaction.atomic():
        # Serializa la numeración de corridas por examen
        ExamModel.objects.select_for_update().get(pk=exam.pk)
        last_run = (
            NizaValidation.objects.filter(exam=exam).aggregate(Max("run_number"))["run_number__max"]
            or 0
        )

        validation = NizaValidation.objects.create(
            exam=exam,
            edition=edition,
            run_number=last_run + 1,
            status=NizaValidationStatus.AI_COMPLETED,
            overall_confidence=max(0.0, min(1.0, overall)),
            summary=summary,
            model_name="rule-based-niza",
            prompt_version=f"json-v1-{edition.year}",
        )

        NizaValidationItem.objects.bulk_create(
            [
                NizaValidationItem(
                    validation=validation,
                    exam_product=data["exam_product"],
                    term=data["term"],
                    current_class=data["current_class"],
                    suggested_class=data["suggested_class"],
                    match_type=data["match_type"],
                    confidence=data["confidence"],
                    is_valid=data["is_valid"],
                    observation=data["observation"],
                )
                for data in items_data
            ],
            batch_size=500,
        )

    return validation
