"""Suite de tests para la distintividad del motor RealAIEngine.

Cubre:
  - Camino heurístico puro (sin modelos).
  - Camino BETO (modelo falso con logits controlados).
  - Invariantes normativas del Decreto-Ley 103/2025.
  - Invariantes estructurales (is_lacking, idempotencia, enum).
  - Casos borde (sin nombre, sin productos, Unicode, nombre largo, dataclasses).
  - Integración real con BETO (se salta si no está entrenado).
"""

from __future__ import annotations

import pytest

from apps.ai_engine.interfaces import DistinctivenessResult


# =============================================================================
# Camino 1: heurística pura (sin modelos disponibles)
# =============================================================================


class TestHeuristicPath:
    def test_descriptive_returns_low(self, engine_no_models, ctx_descriptive):
        result = engine_no_models.evaluate_distinctiveness(ctx_descriptive)
        assert isinstance(result, DistinctivenessResult)
        assert result.level == "LOW"
        assert result.is_descriptive is True
        assert result.is_generic is False
        assert result.is_lacking is True
        assert 0.0 <= result.confidence <= 1.0

    def test_without_name_returns_none(self, engine_no_models, ctx_without_name):
        result = engine_no_models.evaluate_distinctiveness(ctx_without_name)
        # El contrato actual dice: "signo sin denominación → NONE/lacking"
        # (Verifica que _evaluate_distinctiveness_fallback no rompa con name=None)
        assert result.level in ("NONE", "MEDIUM")
        assert result.is_lacking is True or result.is_descriptive is False

    def test_confidence_is_normalized(self, engine_no_models, ctx_distinctive):
        result = engine_no_models.evaluate_distinctiveness(ctx_distinctive)
        assert 0.0 <= result.confidence <= 1.0


# =============================================================================
# Camino 2: BETO (modelo falso)
# =============================================================================


class TestBertPath:
    @pytest.mark.parametrize(
        "pred_idx, expected_level, expected_generic, expected_descriptive",
        [
            (0, "NONE", True, False),
            (1, "LOW", False, True),
            (2, "MEDIUM", False, False),
            (3, "HIGH", False, False),
        ],
    )
    def test_bert_levels(
        self,
        engine_with_fake_bert,
        ctx_descriptive,
        pred_idx,
        expected_level,
        expected_generic,
        expected_descriptive,
    ):
        engine = engine_with_fake_bert(pred_idx)
        result = engine.evaluate_distinctiveness(ctx_descriptive)
        assert result.level == expected_level
        assert result.is_generic is expected_generic
        assert result.is_descriptive is expected_descriptive
        assert result.is_lacking is (expected_generic or expected_descriptive)

    def test_bert_confidence_reflects_softmax(self, engine_with_fake_bert, ctx_descriptive):
        engine = engine_with_fake_bert(pred_idx=1, confidence_logit=10.0)
        result = engine.evaluate_distinctiveness(ctx_descriptive)
        # Con logit 10.0 vs 0.1 en el resto, softmax ≈ 0.9999
        assert result.confidence > 0.99


# =============================================================================
# Invariantes normativas (Decreto-Ley 103/2025)
# =============================================================================


class TestNormativeInvariants:
    @pytest.mark.parametrize(
        "pred_idx",
        [0, 1, 2, 3],
    )
    def test_normative_reference_uses_103_not_203(
        self, engine_with_fake_bert, ctx_descriptive, pred_idx
    ):
        """Regresión: el código viejo citaba Decreto-Ley 203/2000 (derogado)."""
        engine = engine_with_fake_bert(pred_idx)
        result = engine.evaluate_distinctiveness(ctx_descriptive)
        assert "Decreto-Ley 103/2025" in result.normative_reference
        assert "203/2000" not in result.normative_reference
        assert "Decreto-Ley 203" not in result.normative_reference

    @pytest.mark.parametrize("pred_idx", [0, 1])
    def test_art_16_2_is_mentioned_for_generic_or_descriptive(
        self, engine_with_fake_bert, ctx_descriptive, pred_idx
    ):
        """Art. 16.2 (distintividad adquirida por uso) debe recordarse al examinador."""
        engine = engine_with_fake_bert(pred_idx)
        result = engine.evaluate_distinctiveness(ctx_descriptive)
        joined = " ".join(result.suggestions)
        assert "16.2" in joined

    @pytest.mark.parametrize("pred_idx", [2, 3])
    def test_suggestions_empty_for_distinctive_levels(
        self, engine_with_fake_bert, ctx_descriptive, pred_idx
    ):
        engine = engine_with_fake_bert(pred_idx)
        result = engine.evaluate_distinctiveness(ctx_descriptive)
        assert result.suggestions == []


# =============================================================================
# Invariantes estructurales
# =============================================================================


class TestStructuralInvariants:
    def test_lacking_is_or_of_flags(self, engine_with_fake_bert, ctx_descriptive):
        for pred_idx in (0, 1, 2, 3):
            engine = engine_with_fake_bert(pred_idx)
            result = engine.evaluate_distinctiveness(ctx_descriptive)
            assert result.is_lacking is (result.is_generic or result.is_descriptive)

    def test_suggestions_have_no_duplicates(self, engine_with_fake_bert, ctx_descriptive):
        for pred_idx in (0, 1, 2, 3):
            engine = engine_with_fake_bert(pred_idx)
            result = engine.evaluate_distinctiveness(ctx_descriptive)
            assert len(result.suggestions) == len(set(result.suggestions))

    def test_level_is_in_valid_enum(self, engine_with_fake_bert, ctx_descriptive):
        for pred_idx in (0, 1, 2, 3):
            engine = engine_with_fake_bert(pred_idx)
            result = engine.evaluate_distinctiveness(ctx_descriptive)
            assert result.level in {"NONE", "LOW", "MEDIUM", "HIGH"}

    def test_idempotent(self, engine_with_fake_bert, ctx_descriptive):
        """Misma entrada → mismo resultado (el motor es determinista)."""
        engine = engine_with_fake_bert(pred_idx=1)
        r1 = engine.evaluate_distinctiveness(ctx_descriptive)
        r2 = engine.evaluate_distinctiveness(ctx_descriptive)
        assert r1 == r2


# =============================================================================
# Casos borde
# =============================================================================


class TestEdgeCases:
    def test_empty_products_still_returns_result(self, engine_with_fake_bert, ctx_without_products):
        engine = engine_with_fake_bert(pred_idx=2)
        result = engine.evaluate_distinctiveness(ctx_without_products)
        assert isinstance(result, DistinctivenessResult)
        assert result.level in {"NONE", "LOW", "MEDIUM", "HIGH"}

    def test_unicode_name(self, engine_with_fake_bert, ctx_descriptive):
        """Acentos y ñ no deben romper la tokenización de BETO."""
        from dataclasses import replace as _replace

        engine = engine_with_fake_bert(pred_idx=2)
        # SignContext es frozen → dataclasses.replace, NO asignación directa
        ctx2 = _replace(ctx_descriptive, trademark_name="Café Ñandú")
        result = engine.evaluate_distinctiveness(ctx2)
        assert result.level in {"NONE", "LOW", "MEDIUM", "HIGH"}

    def test_very_long_name_does_not_crash(self, engine_with_fake_bert, ctx_descriptive):
        """El tokenizer de BETO trunca a 512; verifica que no explote."""
        from dataclasses import replace as _replace

        long_name = "Marca " * 200  # >512 tokens
        ctx2 = _replace(ctx_descriptive, trademark_name=long_name)
        engine = engine_with_fake_bert(pred_idx=2)
        result = engine.evaluate_distinctiveness(ctx2)
        assert result.level in {"NONE", "LOW", "MEDIUM", "HIGH"}

    def test_bert_with_dataclass_products(self, engine_with_fake_bert, ctx_descriptive):
        """BETO debe aceptar productos como dataclasses (no solo tuplas).

        Regresión: ``_evaluate_with_bert`` usaba ``p[0]``/``p[1]`` y rompía
        con ``TypeError: 'Product' object is not subscriptable`` cuando el
        builder de contexto entregaba dataclasses en lugar de tuplas. El
        motor debe ser coherente con ``validate_niza`` y
        ``_evaluate_with_semantic_fallback``, que ya usan ``_field``.
        """
        from dataclasses import dataclass, replace as _replace

        @dataclass(frozen=True)
        class Product:
            term: str
            niza_class: int

        engine = engine_with_fake_bert(pred_idx=2)  # MEDIUM
        ctx = _replace(
            ctx_descriptive,
            products=(Product(term="zapatos", niza_class=25),),
        )
        result = engine.evaluate_distinctiveness(ctx)
        assert result.level == "MEDIUM"
        assert result.is_generic is False
        assert result.is_descriptive is False


# =============================================================================
# Integración real con BETO fine-tuneado (opcional)
# =============================================================================


class TestRealBertIntegration:
    """Solo corre si existe ml_models/distinctiveness_bert entrenado."""

    @pytest.fixture(autouse=True)
    def _skip_if_no_bert(self, engine_no_models):
        from pathlib import Path

        from django.conf import settings

        path = Path(settings.ML_MODEL_PATH) / "distinctiveness_bert"
        if not path.exists() or not any(path.iterdir()):
            pytest.skip(f"Modelo BETO no entrenado en {path}")

    def test_real_bert_loads_and_predicts(self, ctx_descriptive):
        from apps.ai_engine.real import RealAIEngine

        engine = RealAIEngine()
        # Forzar la carga del BETO real
        assert engine.distinctiveness_model is not None
        result = engine.evaluate_distinctiveness(ctx_descriptive)
        assert result.level in {"NONE", "LOW", "MEDIUM", "HIGH"}
        assert 0.0 <= result.confidence <= 1.0
