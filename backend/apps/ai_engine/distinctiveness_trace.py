"""Constructor determinista de la traza de decisión de distintividad.

Qué es: convierte el RESULTADO de ``evaluate_distinctiveness`` (hechos ya
decididos) en la traza auditable que el frontend muestra en las secciones
"Cómo llegó a esta decisión" y "Criterios evaluados" del tab Distintividad.

Por qué determinista: la traza es AUDITORÍA, no narrativa creativa. Dos
ejecuciones sobre el mismo expediente producen la MISMA traza — es lo que
la hace defendible ante revisión o apelación. El motor puede aportar
señales específicas (``signals``) para enriquecer la evidencia; lo que este
módulo NUNCA hace es inventar hechos que el resultado no declare.

Uso desde cualquier implementación de ``AIEngine.evaluate_distinctiveness``:

    from apps.ai_engine.distinctiveness_trace import build_trace

    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        result = self._evaluate_distinctiveness(ctx)     # lógica actual
        return build_trace(
            ctx,
            result,
            signals=self._distinctiveness_signals(ctx),  # opcional
            model_version=self.version,                  # p. ej. "stub-1.0"
        )

Señales opcionales (todas con default vacío, claves ignoradas si no aplican):

    - ``generic_hits``:     list[str] términos genéricos detectados.
    - ``descriptive_hits``: list[str] términos descriptivos detectados.
    - ``laudatory_hits``:   list[str] términos laudatorios detectados.
    - ``lexicon``:          str nombre del lexicón/catálogo usado (source).

Compatibilidad: si el resultado ya trae traza (motor LLM con salida
estructurada), se devuelve TAL CUAL — ``build_trace`` no sobreescribe.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Solo para anotaciones. Con `from __future__ import annotations`
    # estas son strings en runtime; no se necesita el import real.
    from apps.ai_engine.interfaces import (
        DistinctivenessResult,
        SignContext,
    )

__all__ = ["build_trace"]

_MAX_EVIDENCE_HITS = 3
_MAX_TEXT = 2000

_LEVEL_LABELS = {
    "HIGH": "Alta",
    "MEDIUM": "Media",
    "LOW": "Baja",
    "NONE": "Carencia de distintividad",
}

_SIGN_TYPE_LABELS = {
    "WORD": "denominativo",
    "FIGURATIVE": "figurativo",
    "MIXED": "mixto",
    "THREE_D": "tridimensional",
    "SOUND": "sonoro",
}


def _field(obj: Any, name: str, default: Any = None) -> Any:
    """Lee un campo de un ítem de catálogo (acepta dataclass o dict)."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _cap(text: str, limit: int = _MAX_TEXT) -> str:
    """Trunca el texto al límite del contrato (evidencia/detalle)."""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _tokens(text: str) -> list[str]:
    """Tokeniza un texto para comparación léxica determinista.

    Normalización: casefold + eliminación de diacríticos (NFD descarta las
    marcas combinantes; también descompone la ñ, aceptable para matching).
    Tokens de menos de 3 letras fuera (artículos, preposiciones, "y", "o").
    """
    if not text:
        return []
    normalized = unicodedata.normalize("NFD", text.casefold())
    stripped = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return [t for t in re.split(r"[^a-z0-9]+", stripped) if len(t) >= 3]


def _catalog_hits(ctx: SignContext, name_tokens: set[str]) -> tuple[list[str], list[str]]:
    """Términos de los productos reclamados y del glosario contenidos en el signo.

    Coincidencia por subconjunto de tokens: el término del catálogo aparece
    íntegro dentro del denominativo (la prueba clásica de genéricidad).
    """
    product_hits: list[str] = []
    for term, niza_class in ctx.products:
        term_tokens = set(_tokens(str(term)))
        if term_tokens and term_tokens <= name_tokens:
            product_hits.append(f"{term} (Cl. {niza_class})")

    glossary_hits: list[str] = []
    for item in ctx.glossary:
        term = str(_field(item, "term") or "")
        niza_class = _field(item, "niza_class")
        term_tokens = set(_tokens(term))
        if term_tokens and term_tokens <= name_tokens:
            glossary_hits.append(f"{term} (Cl. {niza_class})")
    return product_hits, glossary_hits


def _resolve_generic_hits(
    ctx: SignContext,
    name_tokens: set[str],
    signals: dict[str, Any],
) -> list[str]:
    """Hits genéricos: señales del motor -> productos -> glosario -> vacío."""
    hits = [str(h) for h in signals.get("generic_hits") or [] if str(h).strip()]
    if hits:
        return hits
    product_hits, glossary_hits = _catalog_hits(ctx, name_tokens)
    if product_hits:
        return product_hits
    return glossary_hits


def _quote_list(hits: list[str], limit: int = _MAX_EVIDENCE_HITS) -> str:
    """Formatea hits como lista citada: «A», «B», «C»."""
    return ", ".join(f"«{h}»" for h in hits[:limit])


def build_trace(
    ctx: SignContext,
    result: DistinctivenessResult,
    *,
    signals: dict[str, Any] | None = None,
    model_version: str = "",
) -> DistinctivenessResult:
    # Import diferido: rompe el ciclo con apps.ai_engine.interfaces.
    # Estos dos SÍ se instancian (ReasoningStep(...), DistinctivenessCriterion(...)),
    # por lo que se necesitan como objetos reales en tiempo de ejecución.
    from apps.ai_engine.interfaces import (
        DistinctivenessCriterion,
        ReasoningStep,
    )

    if result.reasoning_steps or result.criteria:
        return result

    signals = signals or {}
    name_tokens = set(_tokens(ctx.trademark_name))
    generic_hits = _resolve_generic_hits(ctx, name_tokens, signals)
    descriptive_hits = [str(h) for h in signals.get("descriptive_hits") or [] if str(h).strip()]
    laudatory_hits = [str(h) for h in signals.get("laudatory_hits") or [] if str(h).strip()]
    lex_source = str(signals.get("lexicon") or "productos del expediente y glosario Niza")
    level_label = _LEVEL_LABELS.get(result.level, result.level)
    pct = int(round(result.confidence * 100))

    # ------------------------------------------------------------------
    # Pasos del razonamiento (el ÚLTIMO es siempre la decisión)
    # ------------------------------------------------------------------
    steps: list[ReasoningStep] = []

    if ctx.trademark_name:
        type_label = _SIGN_TYPE_LABELS.get(ctx.sign_type, ctx.sign_type)
        steps.append(
            ReasoningStep(
                title="Identificación del signo",
                detail=_cap(
                    f"Se analizó el denominativo «{ctx.trademark_name}» (signo "
                    f"{type_label}), clase de Niza {ctx.niza_class}, con "
                    f"{len(ctx.products)} producto(s)/servicio(s) reclamados."
                ),
            )
        )
    elif ctx.sign_type == "FIGURATIVE":
        steps.append(
            ReasoningStep(
                title="Identificación del signo",
                detail=_cap(
                    f"Signo figurativo sin denominación (Cl. {ctx.niza_class}); "
                    "la distintividad se evaluó sobre la descripción del signo."
                ),
            )
        )
    else:
        steps.append(
            ReasoningStep(
                title="Identificación del signo",
                detail=_cap(
                    f"Signo sin denominación (Cl. {ctx.niza_class}); la "
                    "distintividad se evaluó sobre la descripción del signo."
                ),
            )
        )

    if result.is_generic:
        evidence = _quote_list(generic_hits) or (
            f"el denominativo «{ctx.trademark_name}»" if ctx.trademark_name else ""
        )
        detail = (
            "Se detectó coincidencia con la denominación común del "
            f"producto/servicio reclamado: {evidence}."
            if evidence
            else "Se detectó coincidencia con la denominación común del producto/servicio reclamado."
        )
    else:
        detail = (
            "No se detectaron términos genéricos: el signo no coincide con la "
            "denominación común de los productos reclamados ni con el glosario "
            "de la clase."
        )
    steps.append(ReasoningStep(title="Detección de términos genéricos", detail=_cap(detail)))

    if result.is_descriptive:
        cited = _quote_list(descriptive_hits)
        detail = (
            f"Se detectaron términos meramente descriptivos de las características "
            f"del producto: {cited}."
            if cited
            else "Se detectaron términos meramente descriptivos de las características "
            "de los productos reclamados."
        )
    else:
        detail = "No se detectaron términos meramente descriptivos en el signo."
    steps.append(ReasoningStep(title="Detección de términos descriptivos", detail=_cap(detail)))

    if result.is_lacking:
        detail_ponderacion = (
            "La coincidencia con denominación común y/o términos descriptivos "
            f"configura carencia de capacidad distintiva (confianza del motor: {pct}%)."
        )
    elif result.level == "HIGH":
        detail_ponderacion = (
            "Sin coincidencias genéricas ni descriptivas; el signo se pondera "
            f"con distintividad alta (confianza del motor: {pct}%)."
        )
    elif result.level == "MEDIUM":
        detail_ponderacion = (
            "Sin incurrir en genérico ni puramente descriptivo, el signo conserva "
            f"elementos de fuerza débil; distintividad media (confianza del motor: {pct}%)."
        )
    else:  # LOW o NONE sin carencia declarada explícita
        detail_ponderacion = (
            "La debilidad de los elementos detectados reduce la distintividad a "
            f"nivel {level_label} (confianza del motor: {pct}%)."
        )
    steps.append(
        ReasoningStep(title="Ponderación de la distintividad", detail=_cap(detail_ponderacion))
    )

    decision = f"Decisión del motor: nivel {level_label}."
    if result.is_lacking:
        decision += " Se recomienda análisis humano detallado antes de continuar."
    if result.normative_reference:
        decision += f" Fundamento: {result.normative_reference}"
    steps.append(ReasoningStep(title="Decisión y fundamento", detail=_cap(decision)))

    # ------------------------------------------------------------------
    # Criterios ponderados con veredicto y evidencia
    # ------------------------------------------------------------------
    criteria: list[DistinctivenessCriterion] = []

    if result.is_generic:
        cited = _quote_list(generic_hits) or (
            f"el denominativo «{ctx.trademark_name}»" if ctx.trademark_name else ""
        )
        criteria.append(
            DistinctivenessCriterion(
                key="GENERIC_TERM",
                label="Término genérico",
                impact="WEAKENS",
                evidence=_cap(
                    f"El signo coincide con la denominación común del producto/servicio: {cited}."
                    if cited
                    else "El signo coincide con la denominación común del producto/servicio reclamado."
                ),
                source=lex_source,
            )
        )

    if result.is_descriptive:
        cited = _quote_list(descriptive_hits)
        criteria.append(
            DistinctivenessCriterion(
                key="DESCRIPTIVE_TERM",
                label="Término descriptivo",
                impact="WEAKENS",
                evidence=_cap(
                    f"Términos que describen características de los productos reclamados: {cited}."
                    if cited
                    else "El signo describe características de los productos reclamados."
                ),
                source=lex_source,
            )
        )

    if laudatory_hits:
        criteria.append(
            DistinctivenessCriterion(
                key="LAUDATORY_TERM",
                label="Término laudatorio",
                impact="WEAKENS",
                evidence=_cap(
                    f"Términos que exaltan cualidades del producto sin distinguirlo en el comercio: {_quote_list(laudatory_hits)}."
                ),
                source=lex_source,
            )
        )

    if result.is_lacking and not (result.is_generic or result.is_descriptive):
        criteria.append(
            DistinctivenessCriterion(
                key="LACKING_DISTINCTIVENESS",
                label="Carencia de distintividad",
                impact="WEAKENS",
                evidence=_cap(
                    "El motor configuró carencia de distintividad por otros elementos ponderados."
                ),
                source=lex_source,
            )
        )

    if not result.is_generic and not result.is_descriptive:
        if result.level == "HIGH":
            criteria.append(
                DistinctivenessCriterion(
                    key="COINED_TERM",
                    label="Denominativo de fantasía o arbitrario",
                    impact="STRENGTHENS",
                    evidence=_cap(
                        "El signo no coincide con denominaciones comunes ni con términos "
                        f"descriptivos de la clase {ctx.niza_class}."
                    ),
                    source=lex_source,
                )
            )
        elif result.level == "MEDIUM":
            criteria.append(
                DistinctivenessCriterion(
                    key="SUGGESTIVE",
                    label="Signo sugestivo con elementos débiles",
                    impact="STRENGTHENS",
                    evidence=_cap(
                        "El signo sugiere cualidades de los productos sin describirlas "
                        "literalmente; conserva capacidad distintiva."
                    ),
                    source=lex_source,
                )
            )

    if not criteria:
        criteria.append(
            DistinctivenessCriterion(
                key="NO_MATCH",
                label="Sin coincidencias de lexicón",
                impact="NEUTRAL",
                evidence=_cap(
                    "No se detectaron términos de los catálogos consultados para este signo."
                ),
                source=lex_source,
            )
        )

    return replace(
        result,
        reasoning_steps=steps,
        criteria=criteria,
        model_version=model_version or result.model_version,
    )
