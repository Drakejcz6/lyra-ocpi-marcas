"""StubAIEngine: motor determinista para desarrollo, demo y pruebas.

- Determinista: misma solicitud -> mismos resultados (semilla derivada del
  nombre del signo), necesaria para reproducibilidad académica.
- Latencia simulada configurable (AI_STUB_LATENCY) para validar el polling.
- Reglas embebidas: poder posterior a la presentación es inválido; términos
  genéricos del rubro reducen distintividad; Niza sugiere clases cercanas.
- Traza de decisión: ``evaluate_distinctiveness`` devuelve el resultado con
  la traza auditable (pasos + criterios con evidencia) construida por
  ``distinctiveness_trace.build_trace`` — la muestra el tab Distintividad.
- Punto de extensión del aprendizaje activo: el método `sampling_weight`
  documenta la estrategia prevista de fine-tuning (feedback negativo pesa más).
"""

import time
from datetime import date

from django.conf import settings

from apps.ai_engine.distinctiveness_trace import build_trace
from apps.ai_engine.interfaces import (
    AIEngine,
    AnalysisBundle,
    DistinctivenessResult,
    DraftDictamenResult,
    InterferenceItem,
    InterferenceResult,
    NizaItemResult,
    NizaValidationResult,
    OcrBoundingBox,
    PowerFields,
    PowerIssue,
    PowerValidationResult,
    SignContext,
)

# Marcas de referencia (cuerpo simulado del registro nacional/internacional).
_REFERENCE_MARKS: tuple[dict, ...] = (
    {
        "name": "CAFÉ CUBANO",
        "holder": "Compañía Café Cuba S.A.",
        "niza_class": 30,
        "source": "NATIONAL",
        "registration": "RC-2019-0451",
    },
    {
        "name": "HABANA DORADA",
        "holder": "Destilería Habana S.A.",
        "niza_class": 33,
        "source": "NATIONAL",
        "registration": "RC-2020-1187",
    },
    {
        "name": "ISLA VERDE",
        "holder": "Agroindustrial Isla S.A.",
        "niza_class": 31,
        "source": "NATIONAL",
        "registration": "RC-2018-0233",
    },
    {
        "name": "TROPICANA SUN",
        "holder": "Bebidas del Caribe Ltd.",
        "niza_class": 32,
        "source": "INTERNATIONAL",
        "registration": "INT-88021",
    },
    {
        "name": "PIONERO",
        "holder": "Calzado Pionero S.A.",
        "niza_class": 25,
        "source": "NATIONAL",
        "registration": "RC-1997-0102",
    },
    {
        "name": "GUAYABERA REAL",
        "holder": "Confecciones Real S.A.",
        "niza_class": 25,
        "source": "NATIONAL",
        "registration": "RC-2015-0789",
    },
    {
        "name": "FARO DEL ESTE",
        "holder": "Inversiones Faro S.A.",
        "niza_class": 36,
        "source": "NATIONAL",
        "registration": "RC-2021-0540",
    },
    {
        "name": "MIEL DE MAYABE",
        "holder": "Apícola Mayabe S.A.",
        "niza_class": 30,
        "source": "NATIONAL",
        "registration": "RC-2016-0348",
    },
    {
        "name": "CRISTAL AZUL",
        "holder": "Cerámicas Cristal S.A.",
        "niza_class": 21,
        "source": "NATIONAL",
        "registration": "RC-2012-0066",
    },
    {
        "name": "VAPOR CRIOLLO",
        "holder": "Bebidas Criollas S.A.",
        "niza_class": 32,
        "source": "NATIONAL",
        "registration": "RC-2022-0915",
    },
)

# Términos genéricos por clase para la heurística de distintividad.
_GENERIC_TERMS: dict[int, tuple[str, ...]] = {
    25: ("zapato", "calzado", "camisa", "ropa"),
    30: ("café", "miel", "azúcar", "harina"),
    32: ("agua", "refresco", "bebida", "jugo"),
    33: ("ron", "vino", "licor"),
    35: ("tienda", "venta", "comercio"),
    36: ("banco", "seguro", "financia"),
}

# Clases de Niza con las que suele confundirse cada clase (para sugerencias).
_CLASS_NEIGHBOURS: dict[int, tuple[int, ...]] = {
    25: (18, 24, 26),
    30: (29, 31, 32),
    31: (29, 30, 32),
    32: (30, 33),
    33: (32,),
    35: (36, 42),
    36: (35, 45),
    21: (20, 24),
    11: (7, 9),
}

# Versión de modelo que viaja en la traza de distintividad (modelVersion).
_MODEL_VERSION = "stub-1.0"


class StubAIEngine(AIEngine):
    """Motor stub determinista con latencia simulada (ver módulo)."""

    def _simulate_latency(self) -> None:
        latency = settings.AI_STUB_LATENCY
        if latency > 0:
            time.sleep(latency)

    @staticmethod
    def _seed(ctx: SignContext) -> int:
        # `(or "")`: las marcas figurativas legítimamente no traen
        # denominación (Exam.trademark_name es nullable); con None crasheaba.
        return int(
            __import__("hashlib")
            .sha256((ctx.trademark_name or "").lower().encode())
            .hexdigest()[:12],
            16,
        )

    # ------------------------------------------------------------ metódos --
    def analyze_interferences(self, ctx: SignContext) -> InterferenceResult:
        self._simulate_latency()
        import random

        rng = random.Random(self._seed(ctx))
        candidates = list(_REFERENCE_MARKS)
        rng.shuffle(candidates)
        selected = candidates[: rng.randint(1, 4)]
        items: list[InterferenceItem] = []
        for mark in sorted(selected, key=lambda m: -rng.randint(40, 95)):
            score = float(rng.randint(42, 94))
            same_class = mark["niza_class"] == ctx.niza_class
            types: list[str] = []
            if same_class:
                types += ["PHONETIC", "SEMANTIC"]
            if rng.random() > 0.4:
                types.append("VISUAL")
            if rng.random() > 0.7:
                types.append("CONCEPTUAL")
            if not types:
                types = ["SEMANTIC"]
            items.append(
                InterferenceItem(
                    trademark_name=mark["name"],
                    holder=mark["holder"],
                    niza_class=mark["niza_class"],
                    similarity_types=sorted(set(types)),
                    score=round(score + (8 if same_class else 0), 1),
                    explanation=(
                        f"Coincidencia {', '.join(sorted(set(types))).lower()} con '{mark['name']}' "
                        f"({mark['holder']}) en la clase {mark['niza_class']}"
                        + (" (misma clase del solicitante)." if same_class else ".")
                    ),
                    source=mark["source"],
                    registration_number=mark["registration"],
                    visual_similarity_url=None,
                )
            )
        items.sort(key=lambda item: -item.score)
        return InterferenceResult(items=items)

    def validate_niza(self, ctx: SignContext) -> NizaValidationResult:
        self._simulate_latency()
        import random

        rng = random.Random(self._seed(ctx) ^ 0x515A)
        # `(or "")`: nombre None (marca figurativa) no rompe la tupla fallback.
        products = ctx.products or ((ctx.trademark_name or "", ctx.niza_class),)
        items: list[NizaItemResult] = []
        for term, current in products:
            suggested = current
            confidence = float(rng.randint(88, 98))
            observation = "Clase correcta según la Clasificación de Niza."
            if rng.random() < 0.30:  # 30 % de items con re-clasificación sugerida
                neighbours = _CLASS_NEIGHBOURS.get(current, (current,))
                suggested = rng.choice(neighbours) if neighbours else current
                confidence = float(rng.randint(55, 84))
                observation = (
                    f"Término habitualmente clasificado en la clase {suggested}; "
                    "se sugiere revisar la especificación de productos."
                )
            items.append(
                NizaItemResult(
                    term=term,
                    current_class=current,
                    suggested_class=suggested,
                    confidence=confidence,
                    is_valid=suggested == current,
                    observation=observation,
                )
            )
        overall = min(item.confidence for item in items) if items else 0.0
        invalid = sum(1 for item in items if not item.is_valid)
        summary = (
            "Todos los productos/servicios están correctamente clasificados."
            if invalid == 0
            else f"{invalid} de {len(items)} términos requieren revisión de clase."
        )
        return NizaValidationResult(items=items, overall_confidence=overall, summary=summary)

    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        self._simulate_latency()
        import random

        rng = random.Random(self._seed(ctx) ^ 0xD15C)
        name_display = ctx.trademark_name or "(sin denominación)"
        lowered = (ctx.trademark_name or "").lower()
        # FIX: antes la comprensión coleccionaba la CLAVE del dict (la clase,
        # duplicada por cada palabra que coincidía), no los términos. Mismo
        # booleano `is_generic`, pero ahora la evidencia de la traza cita las
        # palabras genéricas realmente detectadas.
        generic_words = [
            word
            for niza, words in _GENERIC_TERMS.items()
            if niza == ctx.niza_class
            for word in words
            if word in lowered
        ]
        is_generic = bool(generic_words)
        is_descriptive = not is_generic and rng.random() < 0.35
        if is_generic:
            level, confidence = "NONE", float(rng.randint(70, 85))
        elif is_descriptive:
            level, confidence = "LOW", float(rng.randint(72, 88))
        else:
            level, confidence = rng.choice(
                [("HIGH", float(rng.randint(90, 97))), ("MEDIUM", float(rng.randint(78, 89)))]
            )
        lacking = level == "NONE"
        explanation = (
            f"El signo '{name_display}' emplea un término genérico del rubro "
            "designado, por lo que no distingue el origen comercial (carente de distintividad)."
            if is_generic
            else (
                "El signo describe características del producto/servicio designado y requiere "
                "que se demuestre distintividad adquirida."
                if is_descriptive
                else "El signo posee elementos arbitrarios/fantásicos con capacidad distintiva "
                "suficiente para identificar el origen comercial."
            )
        )
        normative_reference = (
            "Decreto-Ley No. 68/1991 'Sobre Marcas y Otros Signos Distintivos', Artículo 8."
        )
        suggestions: list[str] = []
        if is_generic:
            suggestions.append("Añadir un elemento fantasivo que dote de distintividad al signo.")
        if is_descriptive:
            suggestions.append("Sustituir el término descriptivo por una variante arbitraria.")
            suggestions.append(
                "Acreditar distintividad adquirida mediante uso efectivo en el mercado."
            )
        result = DistinctivenessResult(
            level=level,
            is_generic=is_generic,
            is_descriptive=is_descriptive,
            is_lacking=lacking,
            confidence=confidence,
            explanation=explanation,
            normative_reference=normative_reference,
            suggestions=suggestions,
        )
        # Traza auditable: los pasos citan las palabras genéricas detectadas
        # (generic_hits tiene prioridad sobre los hits deterministas que
        # build_trace computa de productos/glosario) y los criterios llevan
        # como `source` el lexicón embebido del stub.
        return build_trace(
            ctx,
            result,
            signals={
                "generic_hits": generic_words,
                "lexicon": "lexicón embebido del StubAIEngine (términos genéricos por clase)",
            },
            model_version=_MODEL_VERSION,
        )

    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        self._simulate_latency()
        import random

        rng = random.Random(self._seed(ctx) ^ 0xD0C3)
        issues: list[PowerIssue] = []
        if not ctx.has_representative:
            issues.append(
                PowerIssue(
                    field="document",
                    message="No se adjuntó documento de poder para esta solicitud.",
                    severity="WARNING",
                )
            )
        elif ctx.power_date is None:
            issues.append(
                PowerIssue(
                    field="powerDate",
                    message="No se pudo extraer la fecha de otorgamiento del poder.",
                    severity="ERROR",
                )
            )
        elif ctx.filed_at is not None and ctx.power_date >= ctx.filed_at:
            # Regla de negocio 5: el poder debe ser anterior a la presentación.
            issues.append(
                PowerIssue(
                    field="powerDate",
                    message=(
                        "La fecha de otorgamiento del poder es posterior a la fecha de "
                        "presentación de la solicitud."
                    ),
                    severity="ERROR",
                )
            )
        else:
            if rng.random() < 0.2:
                issues.append(
                    PowerIssue(
                        field="notaria",
                        message="No se detectó la notaría de otorgamiento en el texto OCR.",
                        severity="WARNING",
                    )
                )
        ocr_confidence = float(rng.randint(88, 97))
        power_date_iso = ctx.power_date.isoformat() if ctx.power_date else None
        fields = PowerFields(
            holder_name=ctx.applicant_name or "",
            representative_name=ctx.representative_name if ctx.has_representative else "",
            power_number=ctx.power_number if ctx.has_representative else "",
            power_date=power_date_iso,
            valid_until=None,
        )
        boxes = [
            OcrBoundingBox(
                "holderName", "Poderdante", 8.0, 12.0, 44.0, 5.0, round(rng.uniform(0.9, 0.99), 2)
            ),
            OcrBoundingBox(
                "representativeName",
                "Apoderado",
                8.0,
                20.0,
                46.0,
                5.0,
                round(rng.uniform(0.88, 0.98), 2),
            ),
            OcrBoundingBox(
                "powerNumber",
                "No. de protocolo",
                8.0,
                28.0,
                30.0,
                5.0,
                round(rng.uniform(0.85, 0.97), 2),
            ),
            OcrBoundingBox(
                "powerDate",
                "Fecha de otorgamiento",
                62.0,
                28.0,
                24.0,
                5.0,
                round(rng.uniform(0.9, 0.99), 2),
            ),
        ]
        ocr_text = (
            "PODER NOTARIAL\n"
            f"El/la ciudadano/a {ctx.applicant_name or '(no identificado)'} concede poder "
            f"especial a {ctx.representative_name or '(no identificado)'} "
            f"para actuar en trámites de propiedad industrial ante la OCPI.\n"
            f"No. de protocolo: {ctx.power_number or '(no detectado)'}\n"
            f"Fecha de otorgamiento: {power_date_iso or '(no detectada)'}"
        )
        return PowerValidationResult(
            document_name=f"poder-{ctx.file_number}.pdf",
            document_url="",
            ocr_text=ocr_text,
            fields=fields,
            issues=issues,
            bounding_boxes=boxes,
            ocr_confidence=ocr_confidence,
        )

    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        self._simulate_latency()
        name_display = ctx.trademark_name or "(sin denominación)"
        max_interference = max((item.score for item in bundle.interferences.items), default=0.0)
        hard_issue = any(issue.severity == "ERROR" for issue in bundle.power.issues)
        invalid_niza = any(not item.is_valid for item in bundle.niza.items)
        lacking = bundle.distinctiveness.is_lacking or bundle.distinctiveness.is_descriptive

        if max_interference >= 80:
            recommendation = "REJECT"
        elif hard_issue or invalid_niza or lacking:
            recommendation = "OBSERVE"
        else:
            recommendation = "APPROVE"

        interference_txt = (
            f"Se detectaron {len(bundle.interferences.items)} interferencias potenciales; la mayor "
            f"puntuación es {max_interference:.0f}/100."
            if bundle.interferences.items
            else "No se detectaron interferencias relevantes en las bases consultadas."
        )
        niza_txt = bundle.niza.summary
        distinct_txt = bundle.distinctiveness.explanation
        power_txt = (
            "La documentación de representación presentó incidencias."
            if hard_issue
            else "La documentación de representación (poder) es válida."
        )

        legal_basis = ["Decreto-Ley No. 68/1991, Artículo 8 (signos registrables)."]
        if recommendation == "REJECT":
            legal_basis.append("Decreto-Ley No. 68/1991, Artículo 9 (marcas no registrables).")
        if lacking:
            legal_basis.append("Decreto-Ley No. 68/1991, Artículo 10 (carentes de distintividad).")
        if invalid_niza:
            legal_basis.append(
                "Clasificación de Niza (10.ª edición) - especificación de productos/servicios."
            )
        if hard_issue:
            legal_basis.append("Resolución de la OCPI sobre representación por apoderados.")

        conclusion = {
            "APPROVE": (
                f"Se propone proceder al registro de la marca '{name_display}' "
                f"(expediente {ctx.file_number}), por no presentarse obstáculos en las "
                "verificaciones de interferencia, clasificación, distintividad ni documentación."
            ),
            "OBSERVE": (
                f"Se propone otorgar al solicitante un plazo para subsanar las observaciones "
                f"identificadas en el examen de la marca '{name_display}' "
                f"(expediente {ctx.file_number})."
            ),
            "REJECT": (
                f"Se propone denegar el registro de la marca '{name_display}' "
                f"(expediente {ctx.file_number}) por riesgo de confusión con signos anteriores."
            ),
        }[recommendation]

        analysis = "\n".join(
            [
                f"1. Interferencias. {interference_txt}",
                f"2. Clasificación de Niza. {niza_txt}",
                f"3. Distintividad. {distinct_txt}",
                f"4. Documentación. {power_txt}",
            ]
        )
        confidence = round(
            min(bundle.niza.overall_confidence, bundle.distinctiveness.confidence), 1
        )
        return DraftDictamenResult(
            conclusion=conclusion,
            legal_basis=legal_basis,
            analysis=analysis,
            recommendation=recommendation,
            confidence=confidence,
        )

    # ------------------------------------------------- aprendizaje activo --
    @staticmethod
    def sampling_weight(decision_type: str) -> float:
        """Peso de muestreo del fine-tuning (aprendizaje activo, regla 8).

        El feedback NEGATIVO (CORRECT/REJECT) pesa
        `settings.AI_FEEDBACK_NEGATIVE_WEIGHT` (default 3.0) frente al
        positivo (ACCEPT y cualquier tipo desconocido) que pesa
        `settings.AI_FEEDBACK_POSITIVE_WEIGHT` (default 1.0). Hallazgo P2.8:
        los pesos YA NO están hardcodeados; se leen de settings en cada
        llamada para que el balance del dataset sea configurable por entorno.
        CONTRATO DEL MOTOR REAL: `RealAIEngine` (docs/REAL_AI_ENGINE.md)
        DEBE leer los mismos settings — nunca re-hardcodear los pesos — para
        que cambiar AI_ENGINE_CLASS no altere el balance del dataset.
        """
        negative_weight = float(settings.AI_FEEDBACK_NEGATIVE_WEIGHT)
        positive_weight = float(settings.AI_FEEDBACK_POSITIVE_WEIGHT)
        if str(decision_type).lower() in {"correct", "reject"}:
            return negative_weight
        return positive_weight


_ = date  # referencia documental
