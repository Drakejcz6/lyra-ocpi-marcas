"""Fixtures globales de pytest para el backend OCPI.

Provee clientes API autenticados por rol y fábricas de dominio. Los tests no
dependen de orden: cada test crea su propio estado con factory_boy.
"""

import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.exams.tests.factories import ExamFactory


@pytest.fixture(autouse=True)
def _isolate_cache() -> Iterator[None]:
    """Aísla la cache (LocMem en pruebas) entre tests.

    Los candados lógicos (apps.common.locks) y las entradas de idempotencia
    viven en la cache: sin este reset, un test contaminaría al siguiente.
    """
    cache.clear()
    yield
    cache.clear()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Salta `@pytest.mark.postgres_only` SOLO en el carril SQLite explícito.

    Desde el hallazgo 4 la suite corre por defecto sobre PostgreSQL real
    (decisión y evidencia: docs/APPS_AUDIT_DB_COMPAT.md), así que las pruebas
    vendor-específicas (triggers append-only de auditoría, hallazgo 3) ya se
    ejecutan en la corrida autoritativa. Solo `OCPI_TEST_SQLITE=1` (carril
    rápido, donde no existen los triggers plpgsql ni los locks de fila) salta
    estos tests.
    """
    from django.db import connection

    if connection.vendor == "postgresql":
        return
    skip = pytest.mark.skip(
        reason="Requiere PostgreSQL real (suite por defecto); carril SQLite: OCPI_TEST_SQLITE=1"
    )
    for item in items:
        if "postgres_only" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def idempotency_key() -> str:
    """Clave Idempotency-Key (UUID v4) lista para los POST críticos."""
    return str(uuid.uuid4())


@pytest.fixture
def api_client() -> APIClient:
    """Cliente API sin autenticar."""
    return APIClient()


def _auth_client(user) -> APIClient:  # type: ignore[no-untyped-def]
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def examiner_user(db):  # type: ignore[no-untyped-def]
    """Usuario EXAMINER de prueba."""
    return UserFactory(role=Role.EXAMINER, username="examiner_t")


@pytest.fixture
def supervisor_user(db):  # type: ignore[no-untyped-def]
    """Usuario SUPERVISOR de prueba."""
    return UserFactory(role=Role.SUPERVISOR, username="supervisor_t")


@pytest.fixture
def admin_user(db):  # type: ignore[no-untyped-def]
    """Usuario ADMIN de prueba."""
    return UserFactory(role=Role.ADMIN, username="admin_t")


@pytest.fixture
def second_admin_user(db):  # type: ignore[no-untyped-def]
    """Segundo ADMIN para pruebas de concurrencia entre administradores."""
    return UserFactory(role=Role.ADMIN, username="admin_t2")


@pytest.fixture
def examiner_client(examiner_user):  # type: ignore[no-untyped-def]
    """Cliente autenticado como EXAMINER."""
    return _auth_client(examiner_user)


@pytest.fixture
def supervisor_client(supervisor_user):  # type: ignore[no-untyped-def]
    """Cliente autenticado como SUPERVISOR."""
    return _auth_client(supervisor_user)


@pytest.fixture
def admin_client(admin_user):  # type: ignore[no-untyped-def]
    """Cliente autenticado como ADMIN."""
    return _auth_client(admin_user)


@pytest.fixture
def exam(examiner_user):  # type: ignore[no-untyped-def]
    """Examen con solicitante, apoderado válido (poder anterior) y productos."""
    return ExamFactory(
        trademark_name="SOL CARIBE",
        niza_class=25,
        products=[("Calzado deportivo", 25), ("Sandalias", 25)],
    )


@pytest.fixture
def analyzed_exam(exam):  # type: ignore[no-untyped-def]
    """Examen con el análisis real del stub ejecutado (AI_COMPLETED)."""
    from apps.common.jobs import create_job
    from apps.exams.tasks import run_analysis

    run_analysis(str(exam.pk), create_job("Análisis de prueba"))
    exam.refresh_from_db()
    return exam


@pytest.fixture
def low_confidence_exam(examiner_user):  # type: ignore[no-untyped-def]
    """Examen con confianza <70 (verificado empíricamente con el stub).

    'MIEL DORADA' (cl. 30) dispara la heurística de término genérico del stub
    y la confianza consolidada resultante es 66.4.
    """
    return ExamFactory(
        trademark_name="MIEL DORADA",
        niza_class=30,
        products=[("Miel natural", 30)],
    )


@pytest.fixture
def bad_power_exam(examiner_user):  # type: ignore[no-untyped-def]
    """Examen con poder POSTERIOR a la presentación (regla 5: issue ERROR)."""
    return ExamFactory(
        trademark_name="LUNA NUEVA",
        niza_class=3,
        products=[("Cosméticos", 3)],
        filed_at=timezone.now().date() - timedelta(days=1),
        representative_power_date=timezone.now().date() + timedelta(days=10),
    )
