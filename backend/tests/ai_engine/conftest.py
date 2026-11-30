"""Fixtures compartidos para los tests del motor de IA."""

from __future__ import annotations

from dataclasses import replace

import pytest

from apps.ai_engine.interfaces import SignContext
from apps.ai_engine.real import RealAIEngine


def _make_ctx(
    name: str | None = "Zapatos Deportivos",
    desc: str = "Calzado para correr",
    products: tuple = (("Zapatos deportivos", 25), ("Calzado", 25)),
    niza: int = 25,
) -> SignContext:
    return SignContext(
        exam_id="test-exam-001",
        file_number="EXP-2026-001",
        trademark_name=name,
        sign_type="WORD" if name else "FIGURATIVE",
        sign_description=desc,
        niza_class=niza,
        products=products,
        applicant_name="Test Corp",
        applicant_country="CU",
    )


@pytest.fixture
def ctx_descriptive() -> SignContext:
    return _make_ctx()


@pytest.fixture
def ctx_generic() -> SignContext:
    return _make_ctx(
        name="Fruta",
        desc="Producto comestible vegetal",
        products=(("Frutas frescas", 31),),
        niza=31,
    )


@pytest.fixture
def ctx_distinctive() -> SignContext:
    return _make_ctx(
        name="Zyrtalox",
        desc="Nombre de fantasía",
        products=(("Calzado", 25),),
        niza=25,
    )


@pytest.fixture
def ctx_without_name() -> SignContext:
    return _make_ctx(name=None, desc="Logotipo abstracto", products=(("Calzado", 25),))


@pytest.fixture
def ctx_without_products() -> SignContext:
    return _make_ctx(products=())


@pytest.fixture
def engine_no_models(monkeypatch) -> RealAIEngine:
    """Motor con todos los modelos desactivados → fuerza heurística pura."""
    engine = RealAIEngine()
    monkeypatch.setattr(RealAIEngine, "semantic_model", property(lambda self: None))
    monkeypatch.setattr(RealAIEngine, "distinctiveness_model", property(lambda self: None))
    monkeypatch.setattr(RealAIEngine, "vision_model", property(lambda self: None))
    return engine


@pytest.fixture
def engine_with_fake_bert(monkeypatch):
    """Motor con un BETO falso que permite elegir la clase predicha.

    IMPORTANTE (bug de ámbito de clases):
      Dentro del cuerpo de una clase, `logits = torch.tensor(logits)` oculta
      el `logits` del ámbito envolvente (el LHS crea un nombre local del
      cuerpo de la clase), así que el RHS lanza NameError. Por eso usamos
      nombres distintos para el tensor externo (`logits_tensor`) y para el
      atributo de la clase (`logits`).
    """

    def _factory(pred_idx: int, confidence_logit: float = 3.0):
        torch = pytest.importorskip("torch")
        engine = RealAIEngine()
        engine._distinctiveness_tokenizer = lambda text, **kw: {}

        raw = [0.1, 0.1, 0.1, 0.1]
        raw[pred_idx] = confidence_logit
        logits_tensor = torch.tensor([raw])

        class FakeOutput:
            logits = logits_tensor  # nombres distintos → sin shadowing

        class FakeModel:
            def eval(self) -> "FakeModel":
                return self

            def __call__(self, **kwargs) -> FakeOutput:
                return FakeOutput()

        engine._distinctiveness_model = FakeModel()
        return engine

    return _factory
