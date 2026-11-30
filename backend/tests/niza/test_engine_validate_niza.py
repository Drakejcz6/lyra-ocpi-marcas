"""Tests exhaustivos de RealAIEngine.validate_niza.

Cubren:
  - Coincidencia exacta en la clase declarada.
  - Coincidencia exacta en OTRA clase (reclasificación).
  - Sin coincidencia exacta (usa jaccard si no hay modelo semántico).
  - Normalización (mayúsculas, acentos, signos).
  - Múltiples productos.
  - Glossary vacío.
  - Products vacíos.
  - overall_confidence y summary.
  - Emisión de progreso.
"""

from __future__ import annotations

import pytest

from apps.ai_engine.interfaces import SignContext


def _ctx(
    *,
    products: tuple,
    glossary: tuple[dict, ...],
    exam_id: str = "test-niza-001",
) -> SignContext:
    """Construye un SignContext para los tests del motor.

    ``products`` acepta:
      - tuplas ``(term, niza_class)``, como en producción
      - objetos con ``.term`` y ``.niza_class``, para probar el
        contrato de ``_field()`` del motor

    ``niza_class`` se deriva del primer producto; si no hay productos,
    se usa 25 como valor por defecto.
    """
    first = products[0] if products else None
    if first is None:
        niza = 25
    elif isinstance(first, tuple):
        niza = int(first[1])
    else:
        niza = int(getattr(first, "niza_class", 25))

    return SignContext(
        exam_id=exam_id,
        file_number="EXP-NIZA-001",
        trademark_name="Test",
        sign_type="WORD",
        sign_description="",
        niza_class=niza,
        products=products,
        glossary=glossary,
    )


# =============================================================================
# Coincidencia exacta en la clase declarada
# =============================================================================


class TestExactMatchInDeclaredClass:
    def test_returns_valid_with_full_confidence(self, engine_no_models, glossary_estatico):
        ctx = _ctx(products=(("zapatos", 25),), glossary=glossary_estatico)
        result = engine_no_models.validate_niza(ctx)

        assert len(result.items) == 1
        item = result.items[0]
        assert item.term == "zapatos"
        assert item.current_class == 25
        assert item.suggested_class == 25
        assert item.is_valid is True
        assert item.confidence == 1.0
        assert "idéntico en la clase declarada" in item.observation

    def test_case_and_accent_insensitive(self, engine_no_models, glossary_estatico):
        # "ZAPATOS" y "Zapatós" deben normalizar a "zapatos"
        for variant in ("ZAPATOS", "Zapatós", "zapatos"):
            ctx = _ctx(products=((variant, 25),), glossary=glossary_estatico)
            result = engine_no_models.validate_niza(ctx)
            assert result.items[0].is_valid is True, f"falló con {variant!r}"

    def test_multiword_term_exact(self, engine_no_models, glossary_estatico):
        ctx = _ctx(
            products=(("prendas de vestir", 25),),
            glossary=glossary_estatico,
        )
        result = engine_no_models.validate_niza(ctx)
        assert result.items[0].is_valid is True
        assert result.items[0].confidence == 1.0


# =============================================================================
# Coincidencia exacta en OTRA clase
# =============================================================================


class TestExactMatchInOtherClass:
    def test_suggests_reclassification(self, engine_no_models, glossary_estatico):
        # "software" existe en clase 9, se declara en 25
        ctx = _ctx(products=(("software", 25),), glossary=glossary_estatico)
        result = engine_no_models.validate_niza(ctx)

        item = result.items[0]
        assert item.term == "software"
        assert item.current_class == 25
        assert item.suggested_class == 9
        assert item.is_valid is False
        assert item.confidence == 1.0  # es una coincidencia EXACTA, solo está mal clasificado
        assert "pertenece a la clase 9" in item.observation
        assert "no a la 25" in item.observation

    def test_reports_all_alternative_classes(self, engine_no_models):
        # Creamos un glossary con el mismo término en dos clases
        glossary = (
            {"term": "ropa", "niza_class": 25},
            {"term": "ropa", "niza_class": 24},
            {"term": "ropa", "niza_class": 35},
        )
        ctx = _ctx(products=(("ropa", 40),), glossary=glossary)
        result = engine_no_models.validate_niza(ctx)
        item = result.items[0]
        assert item.is_valid is False
        assert item.suggested_class == 24  # primera clase en orden ascendente
        # Las tres clases deben aparecer mencionadas
        for cls in ("24", "25", "35"):
            assert cls in item.observation


# =============================================================================
# Sin coincidencia exacta (fallback jaccard)
# =============================================================================


class TestNoExactMatch:
    def test_uses_jaccard_similarity_when_no_exact(self, engine_no_models, glossary_estatico):
        # "zapatos deportivos" no está en el glossary, pero "zapatos" sí.
        # Jaccard = |{zapatos}| / |{zapatos, deportivos}| = 0.5 → 50%
        ctx = _ctx(products=(("zapatos deportivos", 25),), glossary=glossary_estatico)
        result = engine_no_models.validate_niza(ctx)

        item = result.items[0]
        assert item.term == "zapatos deportivos"
        assert item.is_valid is False
        assert 0.0 < item.confidence < 1.0
        assert "zapatos" in item.observation  # menciona el más similar
        assert "sin coincidencia exacta" in item.observation.lower()

    def test_zero_similarity_when_no_overlap(self, engine_no_models, glossary_estatico):
        # "bicicletas" no tiene overlap con ningún término
        ctx = _ctx(products=(("bicicletas", 25),), glossary=glossary_estatico)
        result = engine_no_models.validate_niza(ctx)

        item = result.items[0]
        assert item.is_valid is False
        assert item.confidence == 0.0
        # best_class se mantiene como current cuando no hay match
        assert item.suggested_class == 25
        assert "sin coincidencia exacta" in item.observation.lower()


# =============================================================================
# Múltiples productos
# =============================================================================


class TestMultipleProducts:
    def test_mixed_valid_and_invalid(self, engine_no_models, glossary_estatico):
        ctx = _ctx(
            products=(
                ("zapatos", 25),  # válido
                ("software", 25),  # exacto en otra clase (9)
                ("bicicletas", 25),  # sin match
                ("frutas frescas", 31),  # válido
            ),
            glossary=glossary_estatico,
        )
        result = engine_no_models.validate_niza(ctx)
        assert len(result.items) == 4

        by_term = {it.term: it for it in result.items}
        assert by_term["zapatos"].is_valid is True
        assert by_term["software"].is_valid is False
        assert by_term["software"].suggested_class == 9
        assert by_term["bicicletas"].is_valid is False
        assert by_term["frutas frescas"].is_valid is True


# =============================================================================
# Casos borde
# =============================================================================


class TestEdgeCases:
    def test_empty_products_returns_empty_result(self, engine_no_models, glossary_estatico):
        ctx = _ctx(products=(), glossary=glossary_estatico)
        result = engine_no_models.validate_niza(ctx)
        assert result.items == []
        assert result.overall_confidence == 0.0
        assert result.summary == "Sin productos."

    def test_empty_glossary_still_returns_items(self, engine_no_models):
        ctx = _ctx(products=(("zapatos", 25),), glossary=())
        result = engine_no_models.validate_niza(ctx)

        assert len(result.items) == 1
        item = result.items[0]
        assert item.is_valid is False
        assert item.confidence == 0.0
        # suggested_class = current cuando no hay glossary
        assert item.suggested_class == 25

    def test_empty_term_is_handled(self, engine_no_models, glossary_estatico):
        ctx = _ctx(products=(("", 25),), glossary=glossary_estatico)
        result = engine_no_models.validate_niza(ctx)
        # No debe romper; devuelve un ítem inválido con confidence 0
        assert len(result.items) == 1
        assert result.items[0].is_valid is False
        assert result.items[0].confidence == 0.0

    def test_product_as_dataclass_like(self, engine_no_models, glossary_estatico):
        """El motor acepta tanto tuplas como objetos con .term/.niza_class."""
        from dataclasses import dataclass

        @dataclass
        class Product:
            term: str
            niza_class: int

        ctx = _ctx(
            products=(Product(term="zapatos", niza_class=25),),
            glossary=glossary_estatico,
        )
        result = engine_no_models.validate_niza(ctx)
        assert result.items[0].is_valid is True


# =============================================================================
# Cálculos agregados
# =============================================================================


class TestAggregates:
    def test_overall_confidence_is_average_of_items(self, engine_no_models, glossary_estatico):
        ctx = _ctx(
            products=(
                ("zapatos", 25),  # confidence 1.0
                ("bicicletas", 25),  # confidence 0.0
            ),
            glossary=glossary_estatico,
        )
        result = engine_no_models.validate_niza(ctx)
        # promedio = (1.0 + 0.0) / 2 = 0.5
        assert result.overall_confidence == pytest.approx(0.5)

    def test_summary_counts_reclassifications(self, engine_no_models, glossary_estatico):
        ctx = _ctx(
            products=(
                ("zapatos", 25),  # válido
                ("software", 25),  # inválido (reclasificar)
                ("bicicletas", 25),  # inválido (sin match)
            ),
            glossary=glossary_estatico,
        )
        result = engine_no_models.validate_niza(ctx)
        # 3 productos, 2 requieren revisión
        assert "Validados 3" in result.summary
        assert "2 requieren revisión" in result.summary

    def test_all_valid_summary(self, engine_no_models, glossary_estatico):
        ctx = _ctx(
            products=(
                ("zapatos", 25),
                ("frutas frescas", 31),
            ),
            glossary=glossary_estatico,
        )
        result = engine_no_models.validate_niza(ctx)
        assert "0 requieren revisión" in result.summary


# =============================================================================
# Progreso
# =============================================================================


class TestProgressCallback:
    def test_final_progress_emitted(self, engine_no_models, glossary_estatico):
        calls: list[tuple[int, str]] = []
        ctx = _ctx(products=(("zapatos", 25),), glossary=glossary_estatico)
        engine_no_models.validate_niza(ctx, progress_cb=lambda p, s: calls.append((p, s)))

        # Sin modelo semántico, no hay batch encode, pero SÍ se emite el final
        assert any(p == 65 and "Niza completada" in s for p, s in calls)

    def test_progress_callback_exception_is_swallowed(self, engine_no_models, glossary_estatico):
        def bad_cb(p, s):
            raise RuntimeError("callback roto")

        ctx = _ctx(products=(("zapatos", 25),), glossary=glossary_estatico)
        # No debe propagar la excepción del callback
        result = engine_no_models.validate_niza(ctx, progress_cb=bad_cb)
        assert result.items  # el resultado se devuelve igual
