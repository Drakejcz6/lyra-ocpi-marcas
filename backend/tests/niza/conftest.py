"""Fixtures compartidos para los tests de Niza."""

from __future__ import annotations

from datetime import date

import pytest

from apps.niza.models import NiceClass, NiceEdition, NiceTerm


@pytest.fixture(autouse=True)
def _clear_caches():
    """Limpia los @lru_cache de catálogos entre tests."""
    from apps.exams.tasks import (
        _load_glossary_cached,
        _load_reference_trademarks_cached,
    )

    _load_glossary_cached.cache_clear()
    _load_reference_trademarks_cached.cache_clear()
    yield
    _load_glossary_cached.cache_clear()
    _load_reference_trademarks_cached.cache_clear()


# --------------------------------------------------------------------------- #
# Ediciones
# --------------------------------------------------------------------------- #


@pytest.fixture
def nice_edition_current(db):
    """Edición Niza vigente (única con is_current=True)."""
    return NiceEdition.objects.create(
        year=2026,
        is_current=True,
        effective_from=date(2026, 1, 1),
    )


@pytest.fixture
def nice_edition_old(db):
    """Edición Niza anterior (no vigente)."""
    return NiceEdition.objects.create(
        year=2021,
        is_current=False,
        effective_from=date(2021, 1, 1),
    )


# --------------------------------------------------------------------------- #
# Clases (FK obligatoria a NiceEdition)
# --------------------------------------------------------------------------- #


@pytest.fixture
def nice_class_25(nice_edition_current):
    """Clase 25 (prendas y calzado) de la edición vigente."""
    return NiceClass.objects.create(edition=nice_edition_current, number=25)


@pytest.fixture
def nice_class_9(nice_edition_current):
    """Clase 9 (equipos y software) de la edición vigente."""
    return NiceClass.objects.create(edition=nice_edition_current, number=9)


@pytest.fixture
def nice_class_31(nice_edition_current):
    """Clase 31 (productos agrícolas) de la edición vigente."""
    return NiceClass.objects.create(edition=nice_edition_current, number=31)


# --------------------------------------------------------------------------- #
# Términos (FK obligatoria a NiceEdition y NiceClass; term_raw NOT NULL)
# --------------------------------------------------------------------------- #


@pytest.fixture
def nice_terms(nice_edition_current, nice_class_25, nice_class_9, nice_class_31):
    """Términos mínimos para ejercitar el motor.

    ``NiceTerm`` exige ``term_raw`` y ``term_normalized`` (ambos NOT NULL).
    Para términos simples, ``term_raw == term_normalized``.
    """

    def _term(term_raw: str, term_norm: str, nice_class) -> NiceTerm:
        return NiceTerm.objects.create(
            edition=nice_edition_current,
            nice_class=nice_class,
            term_raw=term_raw,
            term_normalized=term_norm,
        )

    return [
        _term("zapatos", "zapatos", nice_class_25),
        _term("calzado", "calzado", nice_class_25),
        _term("prendas de vestir", "prendas de vestir", nice_class_25),
        _term("programas de ordenador", "programas de ordenador", nice_class_9),
        _term("software", "software", nice_class_9),
        _term("frutas frescas", "frutas frescas", nice_class_31),
    ]


# --------------------------------------------------------------------------- #
# Glossary pre-armado para el motor
# --------------------------------------------------------------------------- #


@pytest.fixture
def glossary_desde_terminos(nice_terms):
    return tuple({"term": t.term_normalized, "niza_class": t.nice_class.number} for t in nice_terms)


@pytest.fixture
def glossary_estatico():
    return (
        {"term": "zapatos", "niza_class": 25},
        {"term": "calzado", "niza_class": 25},
        {"term": "prendas de vestir", "niza_class": 25},
        {"term": "programas de ordenador", "niza_class": 9},
        {"term": "software", "niza_class": 9},
        {"term": "frutas frescas", "niza_class": 31},
    )


# --------------------------------------------------------------------------- #
# Fixtures del motor (compartidos con tests/ai_engine/)
# --------------------------------------------------------------------------- #


@pytest.fixture
def engine_no_models(monkeypatch):
    """Motor con todos los modelos pesados desactivados → fuerza heurística pura."""
    from apps.ai_engine.real import RealAIEngine

    engine = RealAIEngine()
    monkeypatch.setattr(RealAIEngine, "semantic_model", property(lambda self: None))
    monkeypatch.setattr(RealAIEngine, "distinctiveness_model", property(lambda self: None))
    monkeypatch.setattr(RealAIEngine, "vision_model", property(lambda self: None))
    return engine
