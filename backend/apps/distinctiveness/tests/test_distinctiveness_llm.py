"""Tests del análisis de distintividad LLM (fakes: NO requieren GGUF ni GPU).

Dos capas:

- Unitarios con un MODELO FALSO (JSON programado): corren en cualquier
  entorno y verifican el contrato (mapeo de campos, escala de confianza,
  coerción de tipos, matriz de consistencia, fusión con BETO y degradación
  honesta), además de la orquestación del mixin sobre un anfitrión que
  simula la superficie de RealAIEngine.
- Un test de integración optativo que SOLO corre si existen
  ``llama-cpp-python`` y el GGUF (skip silencioso en otro caso) — mismo
  patrón de guardia que los tests de WeasyPrint (except ImportError/OSError).
"""

from __future__ import annotations

import json
import os

import pytest
from django.conf import settings
from django.test import override_settings

import apps.distinctiveness.llm as dmod
from apps.distinctiveness.llm import (
    LLMDistinctivenessAnalyzer,
    LLMDistinctivenessMixin,
    LLMUnavailableError,
)
from apps.ai_engine.interfaces import DistinctivenessResult, SignContext

# ------------------------------------------------------------------ fakes


def _ctx(name: str = "AURORA", **overrides) -> SignContext:
    base = dict(
        exam_id="e-1",
        file_number="F-0001",
        trademark_name=name,
        sign_type="WORD",
        sign_description="Servicios de publicidad",
        niza_class=35,
        products=(("Publicidad", 35),),
    )
    base.update(overrides)
    return SignContext(**base)


class FakeModel:
    """Sustituto de llama_cpp.Llama que devuelve un contenido fijo."""

    def __init__(self, content: str):
        self.content = content
        self.calls: list[dict] = []

    def create_chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        return {"choices": [{"message": {"content": self.content}}]}


def _json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _analyzer_with(content: str, **payload) -> tuple[LLMDistinctivenessAnalyzer, FakeModel]:
    """Analizador con fábrica falsa; payload vacío => content crudo."""
    model = FakeModel(_json(payload) if payload else content)
    analyzer = LLMDistinctivenessAnalyzer(model_factory=lambda **kw: model)
    return analyzer, model


class _LegacyHost:
    """Anfitrión mínimo: simula la superficie de RealAIEngine usada por el mixin."""

    def __init__(self, beto=None, semantic=None, has_beto_model=False):
        self._beto = beto
        self._semantic = semantic
        self._has_beto_model = has_beto_model
        self.bert_calls = 0
        self.semantic_calls = 0
        self.warmup_calls = 0

    @property
    def distinctiveness_model(self):
        return object() if self._has_beto_model else None

    def _evaluate_with_bert(self, ctx, model):
        self.bert_calls += 1
        if self._beto is None:
            raise RuntimeError("BETO no disponible")
        return self._beto

    def _evaluate_with_semantic_fallback(self, ctx):
        self.semantic_calls += 1
        return self._semantic

    def evaluate_distinctiveness(self, ctx):
        # Cadena original de RealAIEngine (BERT -> semántico).
        if self.distinctiveness_model is not None and self._beto is not None:
            return self._evaluate_with_bert(ctx, self.distinctiveness_model)
        return self._evaluate_with_semantic_fallback(ctx)

    def warmup(self):
        self.warmup_calls += 1


def _host(beto=None, semantic=None, has_beto_model=False) -> "LLMDistinctivenessMixin":
    return type("_Host", (LLMDistinctivenessMixin, _LegacyHost), {})(
        beto=beto, semantic=semantic, has_beto_model=has_beto_model
    )


def _patch_singleton(monkeypatch, analyzer):
    monkeypatch.setattr(dmod, "get_distinctiveness_llm_analyzer", lambda: analyzer)


@pytest.fixture(autouse=True)
def _catalogo_y_modo():
    with override_settings(
        AI_GENERIC_TERMS=["TIENDA", "RON", "CAFÉ"],
        AI_DISTINCTIVENESS_LLM_MODE="always",
        AI_DISTINCTIVENESS_LLM_ENABLED=True,
        AI_DISTINCTIVENESS_LLM_BETO_CONF_MIN=0.55,
    ):
        yield


_PAYLOAD_OK = {
    "level": "LOW",
    "is_generic": False,
    "is_descriptive": True,
    "is_lacking": False,
    "confidence": 72,
    "explanation": "El signo describe características de los servicios.",
    "suggestions": ["Ampliar la búsqueda fonética."],
}

# --------------------------------------------------- analizador: caso feliz


def test_mapeo_del_contrato():
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    result = analyzer.evaluate(_ctx())
    assert result is not None
    assert result.level == "LOW"
    assert result.is_generic is False
    assert result.is_descriptive is True
    assert result.is_lacking is False
    # Escala contractual 0-1: el 0-100 del prompt se normaliza.
    assert result.confidence == 0.72
    assert result.explanation == "El signo describe características de los servicios."
    # is_descriptive=True añade la nota de distintividad adquirida por uso.
    assert result.suggestions[0] == "Ampliar la búsqueda fonética."
    assert any("aptitud distintiva por uso" in s for s in result.suggestions[1:])
    # Normativa desde legal_corpus: descriptivo -> Art. 16.1, inciso c).
    assert "Art. 16.1, inciso c)" in result.normative_reference
    assert "Decreto-Ley 103/2025" in result.normative_reference
    # El prompt llega saneado y con instrucción de JSON.
    user_msg = model.calls[0]["messages"][1]["content"]
    assert "SIGNO: AURORA" in user_msg
    assert "responda solo el JSON" in user_msg


def test_prompt_ancla_el_marco_normativo():
    """El prompt del sistema contiene el texto LITERAL de la ley (anti-alucinación)."""
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    analyzer.evaluate(_ctx())
    system_msg = model.calls[0]["messages"][0]["content"]
    assert "Artículo 2.1" in system_msg          # definición de marca
    assert "Artículo 16.1" in system_msg         # prohibiciones absolutas
    assert "exclusiva o esencialmente" in system_msg  # salvedad de los incisos b)/c)
    assert "Artículo 16.2" in system_msg         # aptitud distintiva adquirida por uso
    assert "procedencia geográfica" in system_msg
    assert "NO cites ningún artículo" in system_msg
    assert "GOC-2026-348-O50" in system_msg      # identificación de la fuente


def test_corpus_legal_y_mapa_normativo():
    """legal_corpus: transcripción literal y mapa por nivel verificados."""
    from apps.distinctiveness import legal_corpus

    # Transcripción literal (fragmentos clave del texto oficial).
    assert "que indiquen el género" in legal_corpus.ART_16_1          # inciso b)
    assert "procedencia geográfica" in legal_corpus.ART_16_1          # inciso c)
    assert "exclusiva o esencialmente" in legal_corpus.ART_16_1
    assert "aptitud distintiva" in legal_corpus.ART_16_2              # adquirida por uso
    assert "sirva para distinguir productos o servicios" in legal_corpus.ART_2_1
    assert "incisos a) y c)" in legal_corpus.ART_16_2                 # salvedad del 16.2

    # Mapa normativo por nivel (única fuente de normative_reference).
    assert "inciso b)" in legal_corpus.normative_for("NONE", is_generic=True)
    assert "incisos a), d) y e)" in legal_corpus.normative_for("NONE", is_generic=False)
    assert "inciso c)" in legal_corpus.normative_for("LOW")
    assert "Art. 2.1" in legal_corpus.normative_for("MEDIUM")
    assert "Art. 2.1" in legal_corpus.normative_for("HIGH")
    assert "incisos b) y c)" in legal_corpus.NORMATIVE_RULE_HIT

    # El bloque de prompt ancla los tres artículos.
    block = legal_corpus.normative_block()
    assert "Artículo 2.1" in block and "Artículo 16.1" in block and "Artículo 16.2" in block


def test_termino_generico_fuerte_corta_circuito():
    analyzer, model = _analyzer_with("no debería llamarse", level="HIGH")
    result = analyzer.evaluate(_ctx(name="RON"))
    assert result.level == "NONE"
    assert result.is_generic is True
    assert result.is_lacking is True
    assert result.confidence >= 0.95
    # Normativa del acierto fuerte de reglas: catálogo -> incisos b) y c).
    assert "Art. 16.1, incisos b) y c)" in result.normative_reference
    assert any("uso en Cuba" in s for s in result.suggestions)
    assert model.calls == []  # el LLM ni se consulta
    assert "RON" in result.explanation


def test_termino_generico_monopalabra_con_tilde():
    analyzer, model = _analyzer_with("", level="MEDIUM")
    result = analyzer.evaluate(_ctx(name="cafÉ"))
    assert result.is_generic is True and result.level == "NONE"
    assert model.calls == []


def test_termino_contenido_en_compuesto_no_fuerza_generico():
    payload = dict(_PAYLOAD_OK, level="MEDIUM", is_descriptive=False)
    analyzer, model = _analyzer_with("", **payload)
    result = analyzer.evaluate(_ctx(name="RON Isla"))
    assert result.is_generic is False  # un compuesto NO es genérico per se
    assert model.calls != []  # sí se consulta al LLM
    user_msg = model.calls[0]["messages"][1]["content"]
    assert "AVISO DEL CATÁLOGO" in user_msg and "RON" in user_msg
    assert any("RON" in s for s in result.suggestions)
    assert result.explanation.startswith("[Catálogo genérico: RON]")


def test_coercion_de_tipos_blandos():
    payload = {
        "level": "medium",
        "is_generic": "false",
        "is_descriptive": "false",
        "is_lacking": 0,
        "confidence": 0.85,
        "explanation": "",
        "suggestions": "una sola recomendación",
    }
    analyzer, _ = _analyzer_with("", **payload)
    result = analyzer.evaluate(_ctx())
    assert result.level == "MEDIUM"
    assert result.is_generic is False
    assert result.is_descriptive is True
    assert result.is_lacking is False
    assert result.confidence == 0.85  # 0-1 se respeta tal cual
    assert result.suggestions == ["una sola recomendación"]
    assert result.explanation  # nunca vacío


def test_matriz_de_consistencia_generico():
    payload = dict(_PAYLOAD_OK, level="HIGH", is_generic=True, is_descriptive=False)
    analyzer, _ = _analyzer_with("", **payload)
    result = analyzer.evaluate(_ctx())
    assert result.level == "NONE"
    assert result.is_lacking is True


def test_matriz_de_consistencia_descriptivo_y_lacking():
    payload = dict(_PAYLOAD_OK, level="HIGH", is_descriptive=True)
    analyzer, _ = _analyzer_with("", **payload)
    assert analyzer.evaluate(_ctx()).level == "LOW"

    payload2 = dict(_PAYLOAD_OK, level="MEDIUM", is_descriptive=False, is_lacking=True)
    analyzer2, _ = _analyzer_with("", **payload2)
    assert analyzer2.evaluate(_ctx()).level == "LOW"


def test_nivel_invalido_cae_a_medium():
    payload = dict(_PAYLOAD_OK, level="SUPER", is_descriptive=False)
    analyzer, _ = _analyzer_with("", **payload)
    result = analyzer.evaluate(_ctx())
    assert result.level == "MEDIUM"


# ---------------------------------------------------- fusión con BETO


def test_fusion_acuerdo_suma_confianza():
    beto = DistinctivenessResult(
        level="LOW", is_generic=False, is_descriptive=True, is_lacking=False,
        confidence=0.70, explanation="BETO dice LOW.",
    )
    analyzer, _ = _analyzer_with("", **_PAYLOAD_OK)  # LLM también dice LOW
    result = analyzer.evaluate(_ctx(), beto_result=beto)
    assert result.level == "LOW"
    assert result.confidence == 0.77  # max(0.72, 0.70) + 0.05
    assert "coinciden" in result.explanation


def test_fusion_discrepancia_recorta_y_pide_revision():
    beto = DistinctivenessResult(
        level="HIGH", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.90, explanation="BETO dice HIGH.",
    )
    analyzer, _ = _analyzer_with("", **_PAYLOAD_OK)  # LLM dice LOW
    result = analyzer.evaluate(_ctx(), beto_result=beto)
    assert result.level == "LOW"  # gana el LLM
    assert result.confidence == 0.72  # tope 0.80 no alcanza (0.72 < 0.80)
    assert "discrepa" in result.explanation
    assert any("Revisión humana" in s for s in result.suggestions)


def test_fusion_discrepancia_confianza_tope_080():
    beto = DistinctivenessResult(
        level="HIGH", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.50, explanation="BETO dice HIGH.",
    )
    payload = dict(_PAYLOAD_OK, confidence=95)
    analyzer, _ = _analyzer_with("", **payload)
    result = analyzer.evaluate(_ctx(), beto_result=beto)
    assert result.level == "LOW"
    assert result.confidence == 0.80  # 0.95 recortado por discrepancia


# ---------------------------------------------------- degradación honesta


def test_salida_no_json_degrada_a_none():
    analyzer, _ = _analyzer_with("La marca es claramente distintiva. Fin.")
    assert analyzer.evaluate(_ctx()) is None


def test_modelo_no_disponible_degrada_a_none():
    def factory(**kw):
        raise LLMUnavailableError("sin lib")

    analyzer = LLMDistinctivenessAnalyzer(model_factory=factory)
    assert analyzer.evaluate(_ctx()) is None
    assert analyzer.available is False


def test_warmup_idempotente_y_a_prueba_de_fallos():
    calls = []

    def factory_ok(**kw):
        calls.append(kw)
        return FakeModel("{}")

    analyzer = LLMDistinctivenessAnalyzer(model_factory=factory_ok)
    analyzer.warmup()
    analyzer.warmup()
    assert len(calls) == 1
    assert analyzer.available is True

    def factory_boom(**kw):
        raise RuntimeError("boom")

    analyzer2 = LLMDistinctivenessAnalyzer(model_factory=factory_boom)
    analyzer2.warmup()  # no lanza
    analyzer2.warmup()
    assert analyzer2.available is False


def test_fabrica_por_defecto_rechaza_ruta_invalida():
    """La validación del GGUF vive en la fábrica por defecto, no en kwargs."""
    from apps.distinctiveness.llm import _default_model_factory

    with pytest.raises(LLMUnavailableError):
        _default_model_factory(model_path="")
    with pytest.raises(LLMUnavailableError):
        _default_model_factory(model_path="/definitivamente/no/existe.gguf")
    with pytest.raises(LLMUnavailableError):
        _default_model_factory(model_path="/tmp/no-es-un-gguf.bin")


@override_settings(LLM_MODEL_PATH="/definitivamente/no/existe.gguf")
def test_sin_gguf_configurado_degrada_sin_explotar():
    analyzer = LLMDistinctivenessAnalyzer()  # fábrica por defecto real
    assert analyzer.evaluate(_ctx()) is None
    assert analyzer.available is False


# --------------------------------------------------- mixin (orquestación)


def test_mixin_rules_primero(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    host = _host(beto=None, semantic=None, has_beto_model=True)
    result = host.evaluate_distinctiveness(_ctx(name="RON"))
    assert result.level == "NONE" and result.is_generic
    assert model.calls == []
    assert host.bert_calls == 0


def test_mixin_modo_always_llm_primario(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    beto = DistinctivenessResult(
        level="HIGH", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.9, explanation="BETO dice HIGH.",
    )
    host = _host(beto=beto, semantic=None, has_beto_model=True)
    result = host.evaluate_distinctiveness(_ctx())
    assert result.level == "LOW"  # el LLM manda
    assert host.bert_calls == 1  # BETO participó como segunda opinión
    assert "discrepa" in result.explanation


def test_mixin_modo_off_usa_cadena_original(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    semantic = DistinctivenessResult(
        level="MEDIUM", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.6, explanation="semántico",
    )
    host = _host(semantic=semantic)
    with override_settings(AI_DISTINCTIVENESS_LLM_MODE="off"):
        result = host.evaluate_distinctiveness(_ctx())
    assert result is semantic
    assert model.calls == []


def test_mixin_modo_fallback_beto_confiado_no_consulta_llm(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    beto = DistinctivenessResult(
        level="LOW", is_generic=False, is_descriptive=True, is_lacking=False,
        confidence=0.90, explanation="BETO confiado.",
    )
    host = _host(beto=beto, semantic=None, has_beto_model=True)
    with override_settings(AI_DISTINCTIVENESS_LLM_MODE="fallback"):
        result = host.evaluate_distinctiveness(_ctx(name="RON Isla"))
    # decorate() devuelve una copia decorada del resultado BETO.
    assert result.level == beto.level
    assert result.confidence == beto.confidence
    assert model.calls == []
    assert any("RON" in s for s in result.suggestions)  # decorado con pistas


def test_mixin_modo_fallback_beto_inseguro_consulta_llm(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    beto = DistinctivenessResult(
        level="MEDIUM", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.30, explanation="BETO inseguro.",
    )
    host = _host(beto=beto, semantic=None, has_beto_model=True)
    with override_settings(AI_DISTINCTIVENESS_LLM_MODE="fallback"):
        result = host.evaluate_distinctiveness(_ctx())
    assert result.level == "LOW"  # refinado por el LLM
    assert model.calls != []


def test_mixin_llm_caido_degrada_a_beto_decorado(monkeypatch):
    analyzer, _ = _analyzer_with("salida sin json")
    _patch_singleton(monkeypatch, analyzer)
    beto = DistinctivenessResult(
        level="LOW", is_generic=False, is_descriptive=True, is_lacking=False,
        confidence=0.70, explanation="BETO dice LOW.",
    )
    host = _host(beto=beto, semantic=None, has_beto_model=True)
    result = host.evaluate_distinctiveness(_ctx(name="RON Isla"))
    assert result.level == beto.level
    assert result.confidence == beto.confidence
    assert any("RON" in s for s in result.suggestions)


def test_mixin_llm_y_beto_ausentes_usan_semantico(monkeypatch):
    def factory(**kw):
        raise LLMUnavailableError("sin lib")

    analyzer = LLMDistinctivenessAnalyzer(model_factory=factory)
    _patch_singleton(monkeypatch, analyzer)
    semantic = DistinctivenessResult(
        level="MEDIUM", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.5, explanation="semántico",
    )
    host = _host(semantic=semantic)
    result = host.evaluate_distinctiveness(_ctx())
    assert result is semantic
    assert host.semantic_calls == 1


def test_mixin_warmup_encadena(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    host = _host()
    host.warmup()
    assert host.warmup_calls == 1
    assert analyzer.available is True


def test_mixin_habilitado_false_usa_cadena_original(monkeypatch):
    analyzer, model = _analyzer_with("", **_PAYLOAD_OK)
    _patch_singleton(monkeypatch, analyzer)
    semantic = DistinctivenessResult(
        level="MEDIUM", is_generic=False, is_descriptive=False, is_lacking=False,
        confidence=0.6, explanation="semántico",
    )
    host = _host(semantic=semantic)
    with override_settings(AI_DISTINCTIVENESS_LLM_ENABLED=False):
        result = host.evaluate_distinctiveness(_ctx())
    assert result is semantic
    assert model.calls == []


# ------------------------------------- integración real (optativa, con skip)


def test_integracion_con_modelo_real_si_existe():
    """Smoke test con el GGUF real: skip si faltan lib o modelo."""
    try:
        import llama_cpp  # noqa: F401
    except (ImportError, OSError):
        pytest.skip("llama-cpp-python no instalado")
    model_path = str(getattr(settings, "LLM_MODEL_PATH", "") or "")
    if not model_path or not os.path.exists(model_path):
        pytest.skip("GGUF no presente en LLM_MODEL_PATH")

    analyzer = LLMDistinctivenessAnalyzer()
    analyzer.warmup()
    if not analyzer.available:
        pytest.skip("El modelo no pudo cargarse (ver logs del worker)")

    result = analyzer.evaluate(_ctx(name="ZENIT", sign_description="Consultoría"))
    assert result is not None
    assert result.level in ("HIGH", "MEDIUM", "LOW", "NONE")
    assert 0.0 <= result.confidence <= 1.0
    assert result.normative_reference
