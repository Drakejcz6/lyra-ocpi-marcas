"""Guardas de portabilidad de datos (hallazgo 4).

DECISIÓN (informe de auditoría: docs/APPS_AUDIT_DB_COMPAT.md): la suite corre
por defecto sobre PostgreSQL 16 real y el modelo de datos debe PERMANECER
100% portable SQLite/PostgreSQL. Estas pruebas hacen EJECUTABLE la decisión:
si alguien reintroduce una feature PostgreSQL-específica, la suite falla con
un mensaje accionable en lugar de validar en silencio un esquema que el
carril SQLite no replicaría.

Reglas vigiladas:

1. Ningún campo/índice de `django.contrib.postgres` (ArrayField, HStoreField,
   RangeField, GinIndex, ...): el esquema de producción y el del carril
   rápido deben seguir siendo el mismo DDL lógico.
2. Ninguna consulta ORM con lookups JSON/array de semántica divergente entre
   vendors (`payload__contains` = jsonb containment en PG, NO soportado en
   SQLite; `has_key*`/`overlap` = índices GIN en PG, secuenciales en SQLite):
   JSONField se usa SOLO como almacenamiento de resultados (blob).
3. El transform `length` (única extensión de lookup registrada en el
   proyecto) y la CHECK constraint que lo usa se comportan idénticamente en
   ambos vendors (LENGTH()/length() existen en los dos).
4. El almacenamiento JSONField conserva tipos con fidelidad en el vendor
   activo (acentos, null, bools, listas, anidados).
5. La suite POR DEFECTO corre sobre PostgreSQL: solo el carril explícito
   OCPI_TEST_SQLITE=1 puede reportar vendor "sqlite".
6. La búsqueda del glosario no depende de la collation del vendor
   (fold_text denormaliza; mitigación declarada en el informe).

Cualquier excepción futura DEBE: (1) declararse aquí con justificación,
(2) cubrirse con tests `@pytest.mark.postgres_only` y (3) documentarse en
README §5 y en el informe APPS_AUDIT_DB_COMPAT.md.
"""

import os
import re
from pathlib import Path
from typing import cast

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.postgres.fields import ArrayField, HStoreField
from django.contrib.postgres.fields.ranges import RangeField
from django.contrib.postgres.indexes import (
    BrinIndex,
    BTreeIndex,
    GinIndex,
    GistIndex,
    HashIndex,
    SpGistIndex,
)
from django.db import IntegrityError, connection, models, transaction

from apps.decisions.models import Decision, DecisionType
from apps.exams.models import Exam
from apps.exams.tests.factories import ExamFactory
from apps.glossary.models import NizaGlossaryItem
from apps.glossary.selectors import search_terms
from apps.model_registry.models import ModelVersion

FORBIDDEN_FIELDS = (ArrayField, HStoreField, RangeField)
FORBIDDEN_INDEXES = (BrinIndex, BTreeIndex, GinIndex, GistIndex, HashIndex, SpGistIndex)

# Lookups JSON/array con semántica divergente o no soportados en SQLite
# (Django los resuelve con jsonb/GIN en PostgreSQL y con JSON1 en SQLite).
DIVERGENT_JSON_LOOKUPS = (
    "contains",
    "contained_by",
    "has_key",
    "has_keys",
    "has_any_keys",
    "overlap",
)


def _sqlite_lane() -> bool:
    """True si la corrida usa el carril SQLite explícito (OCPI_TEST_SQLITE=1)."""
    return os.environ.get("OCPI_TEST_SQLITE", "").strip().lower() in {"1", "true"}


def _json_field_names() -> set[str]:
    """Nombres de TODOS los JSONField concretos de los modelos del proyecto."""
    return {
        field.name
        for model in apps.get_models()
        for field in model._meta.fields
        if isinstance(field, models.JSONField)
    }


# ------------------------------------------------- regla 1: esquema portable


def test_models_do_not_use_postgres_only_fields_or_indexes() -> None:
    """Ningún modelo declara campos/índices de `django.contrib.postgres`.

    La auditoría del hallazgo 4 certificó 0 usos (16 JSONField portables,
    0 ArrayField/HStoreField/GinIndex). Esta guarda impide que un
    "ArrayField en SQLite" implícito reaparezca: haría que el carril SQLite
    valide un esquema distinto al de producción.
    """
    offenders: list[str] = []
    for model in apps.get_models():
        for field in model._meta.fields:
            if isinstance(field, FORBIDDEN_FIELDS):
                offenders.append(f"{model.__qualname__}.{field.name} ({type(field).__name__})")
        for index in model._meta.indexes:
            if isinstance(index, FORBIDDEN_INDEXES):
                offenders.append(
                    f"{model.__qualname__}.indexes[{index.name}] ({type(index).__name__})"
                )
    assert offenders == [], (
        "Campos/índices PostgreSQL-específicos detectados (hallazgo 4, "
        "docs/APPS_AUDIT_DB_COMPAT.md): el carril SQLite dejaría de replicar "
        "el esquema de producción. Usa equivalentes portables (JSONField + "
        "normalización) o declara la excepción justificada en las guardas y "
        "documenta. Ofensores: " + "; ".join(offenders)
    )


# ------------------------------------- regla 2: sin lookups JSON divergentes


def test_no_divergent_json_or_array_lookups_in_source() -> None:
    """Ninguna consulta ORM usa lookups JSON/array divergentes entre vendors.

    Escaneo estático del código de `apps` (fuera de migrations/tests): solo
    se marcan los sufijos aplicados a nombres de JSONField reales, de modo
    que `__contains` sigue permitido sobre campos de texto (LIKE portable)
    pero prohibido sobre JSONField (jsonb containment en PG, no soportado en
    SQLite).
    """
    offenders: list[str] = []
    root = Path(settings.BASE_DIR)
    json_names = _json_field_names()
    for path in sorted(root.glob("apps/**/*.py")):
        if any(part in {"migrations", "tests"} for part in path.parts):
            continue
        source = path.read_text(encoding="utf-8")
        for name in sorted(json_names):
            for lookup in DIVERGENT_JSON_LOOKUPS:
                pattern = re.compile(rf"\b{name}__{lookup}\b")
                if pattern.search(source):
                    offenders.append(f"{path.relative_to(root)}: {name}__{lookup}")
    assert offenders == [], (
        "Lookups JSON con semántica divergente SQLite/PostgreSQL detectados "
        "(hallazgo 4): JSONField se usa SOLO como almacenamiento. Si se "
        "necesitaran consultas por claves JSON, exige GinIndex en PostgreSQL "
        "(no existe en SQLite) y declara la excepción en estas guardas + "
        "README §5 + informe. Ofensores: " + "; ".join(offenders)
    )


# ---------------------------------- regla 3: Length transform + CHECK portable


def test_length_lookup_and_check_constraint_are_vendor_portable(db) -> None:  # type: ignore[no-untyped-def]
    """`Length` + CHECK `decision_justification_min_length`: igual en ambos vendors.

    SQLite (LENGTH()) y PostgreSQL (length()) implementan la misma semántica
    para TEXT; la única extensión de lookup del proyecto no diverge y la
    constraint falla como IntegrityError en ambos. El INSERT directo modela
    el nivel BD (el flujo de negocio pasa por decisions.services, que genera
    su AuditEvent en transacción atómica).
    """
    exam_largo = cast(Exam, ExamFactory(trademark_name="PORTABILIDAD LARGO"))
    exam_corto = cast(Exam, ExamFactory(trademark_name="PORTABILIDAD CORTO"))
    decision_larga = Decision.objects.create(
        exam=exam_largo,
        decision=DecisionType.CORRECT,
        justification="x" * 25,  # >= 20: cumple la CHECK para CORRECT
    )
    Decision.objects.create(
        exam=exam_corto,
        decision=DecisionType.ACCEPT,
        justification="ok",  # < 20: válido porque ACCEPT no exige justificación
    )

    # Paridad del transform: exactamente el registro largo.
    assert list(Decision.objects.filter(justification__length__gte=20)) == [decision_larga]

    # Paridad de la CHECK constraint a nivel de base de datos.
    with pytest.raises(IntegrityError), transaction.atomic():
        Decision.objects.create(
            exam=cast(Exam, ExamFactory(trademark_name="PORTABILIDAD VIOLENTA")),
            decision=DecisionType.CORRECT,
            justification="muy corta",
        )


# ------------------------------------------- regla 4: JSONField conservativo


def test_jsonfield_storage_preserves_types_on_active_vendor(db) -> None:  # type: ignore[no-untyped-def]
    """JSONField almacena y recupera con fidelidad en el vendor activo.

    Acentos, null, bools, listas y anidados sobreviven el round-trip
    (SQLite JSON1 / PostgreSQL jsonb). El día que el motor de IA real
    cambie la forma de los payloads, esta prueba sigue garantizando el
    almacenamiento en CUALQUIER vendor de la matriz.
    """
    metrics: dict = {
        "precision": 0.9123,
        "recall": 0.87,
        "f1": 0.89,
        "accuracy": 0.9,
        "nizaClasses": [25, 30, 45],
        "detalle": {"ok": True, "nulo": None, "nota": "Español: ñ, áéíóú — Café"},
    }
    version = ModelVersion.objects.create(version="portabilidad-1", metrics=metrics)
    version.refresh_from_db()
    assert version.metrics == metrics


# ------------------------------------------- regla 5: vendor por defecto es PG


def test_default_test_vendor_is_postgresql() -> None:
    """`pytest` a secas corre sobre PostgreSQL real (decisión del hallazgo 4).

    Es la verificación viviente de la decisión: la corrida autoritativa debe
    reportar vendor `postgresql`. Solo el carril explícito
    OCPI_TEST_SQLITE=1 puede reportar `sqlite` (se salta con justificación).
    """
    if _sqlite_lane():
        pytest.skip(
            "Carril SQLite explícito (OCPI_TEST_SQLITE=1): la decisión del "
            "hallazgo 4 permite el carril rápido; la autoridad es la suite PG."
        )
    assert connection.vendor == "postgresql", (
        "La suite por defecto debe correr sobre PostgreSQL real "
        "(docs/APPS_AUDIT_DB_COMPAT.md). Vendor activo: "
        f"{connection.vendor}."
    )


# ------------------------------ regla 6: búsqueda del glosario sin collation


def test_glossary_search_folds_accents_portably(db) -> None:  # type: ignore[no-untyped-def]
    """'CAFÉ' encuentra 'Café' en AMBOS vendors (mitigación de collation).

    SQLite LIKE solo pliega ASCII y el ILIKE de PostgreSQL depende del
    locale: por eso `NizaGlossaryItem` denormaliza `search_text` ya plegado
    (`fold_text`) y la consulta (`search_text__icontains`) nunca depende de
    la collation del vendor. Ver informe §Divergencias residuales.
    """
    NizaGlossaryItem.objects.create(
        niza_class=1, term="Café", class_description="Bebidas", synonyms=["coffee"]
    )
    assert list(search_terms("CAFÉ").values_list("term", flat=True)) == ["Café"]
    assert list(search_terms("coffee").values_list("term", flat=True)) == ["Café"]
