"""Pruebas del glosario de Niza: búsqueda por término/sinónimo y límite 50."""

import pytest
from rest_framework.test import APIClient

from apps.glossary.models import NizaGlossaryItem

pytestmark = pytest.mark.django_db

GLOSSARY_URL = "/api/v1/glossary/niza"

ITEM_KEYS = {"term", "nizaClass", "classDescription", "synonyms"}


def _seed_glossary() -> None:
    """Siembra términos representativos de las clases del contrato."""
    datos = [
        (25, "Calzado", "Prendas para los pies", ["zapatos", "botas"]),
        (25, "Camiseta", "Prendas de vestir superiores", ["playera", "remera"]),
        (30, "Café", "Café en grano o molido", ["coffee"]),
        (30, "Miel", "Producto apícola", ["miel de abeja"]),
        (32, "Agua mineral", "Aguas embotelladas", ["agua embotellada"]),
        (33, "Ron", "Bebidas alcohólicas destiladas", ["aguardiente de caña"]),
        (35, "Publicidad", "Servicios de publicidad", ["advertising"]),
        (36, "Seguros", "Servicios financieros de aseguramiento", ["insurance"]),
        (21, "Vajilla", "Utensilios de mesa", ["platos"]),
        (11, "Lámparas", "Aparatos de iluminación", ["focos"]),
    ]
    for klass, term, desc, synonyms in datos:
        NizaGlossaryItem.objects.create(
            niza_class=klass, term=term, class_description=desc, synonyms=synonyms
        )


def test_busqueda_por_termino(examiner_client: APIClient) -> None:
    """q=caf devuelve el término 'Café' (icontains)."""
    _seed_glossary()
    results = examiner_client.get(GLOSSARY_URL, {"q": "caf"}).json()
    assert [item["term"] for item in results] == ["Café"]
    assert set(results[0]) == ITEM_KEYS
    assert results[0]["nizaClass"] == 30


def test_busqueda_por_sinonimo(examiner_client: APIClient) -> None:
    """La búsqueda cubre sinónimos denormalizados en search_text."""
    _seed_glossary()
    results = examiner_client.get(GLOSSARY_URL, {"q": "insurance"}).json()
    assert [item["term"] for item in results] == ["Seguros"]

    results = examiner_client.get(GLOSSARY_URL, {"q": "playera"}).json()
    assert [item["term"] for item in results] == ["Camiseta"]


def test_busqueda_insensible_acentos_es_sencilla(examiner_client: APIClient) -> None:
    """Búsqueda básica (icontains): 'ron' encuentra Ron; sin q devuelve todos."""
    _seed_glossary()
    results = examiner_client.get(GLOSSARY_URL, {"q": "ron"}).json()
    assert any(item["term"] == "Ron" for item in results)

    todas = examiner_client.get(GLOSSARY_URL).json()
    assert len(todas) == 10


def test_limite_50_resultados(examiner_client: APIClient) -> None:
    """El endpoint limita a 50 ítems aunque haya más coincidencias."""
    for i in range(60):
        NizaGlossaryItem.objects.create(niza_class=25, term=f"Término {i:03d}")
    response = examiner_client.get(GLOSSARY_URL)
    assert response.status_code == 200
    assert len(response.json()) == 50


def test_sin_resultados_devuelve_lista_vacia(examiner_client: APIClient) -> None:
    _seed_glossary()
    results = examiner_client.get(GLOSSARY_URL, {"q": "xyzque-no-existe"}).json()
    assert results == []


def test_search_text_recalculado_al_guardar() -> None:
    """El campo denormalizado incluye término + descripción + sinónimos."""
    item = NizaGlossaryItem.objects.create(
        niza_class=33, term="Vino", class_description="Bebidas fermentadas", synonyms=["wine"]
    )
    assert "vino" in item.search_text.lower()
    assert "wine" in item.search_text.lower()
    assert "fermentadas" in item.search_text.lower()
