"""Pruebas de la paginación explícita de GET /users (hallazgo P2.12).

El contrato de listado es `Paginated<User>` — la MISMA forma que exams y
audit-logs ({count, next, previous, results}) con parámetros `page` y
`pageSize` (DefaultPagination: page_size 20, max 200) — consumida así por el
frontend (http-client: `Promise<Paginated<User>>`).
"""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

USERS_URL = "/api/v1/users"


def test_users_paginated_shape(admin_client: APIClient) -> None:
    """GET /users -> {count, next, previous, results} con User camelCase dentro.

    El listado NUNCA es una lista plana: la forma paginada es contractual y
    coherente con el resto de listados del sistema (exams, audit-logs).
    """
    response = admin_client.get(USERS_URL)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"count", "next", "previous", "results"}
    assert isinstance(body["results"], list)
    assert body["count"] >= 1
    assert len(body["results"]) <= 20  # page_size por defecto
    assert all(
        {"id", "username", "firstName", "role", "isActive"} <= set(item) for item in body["results"]
    )


def test_users_page_size_respected(admin_client: APIClient) -> None:
    """`pageSize` controla el tamaño de página (25 usuarios -> pageSize=10).

    Crea 25 usuarios adicionales (26 con el admin autenticado): con
    pageSize=10 la página 1 trae EXACTAMENTE 10 resultados, `next` apunta a
    la página 2 y `previous` es null; sin parámetro, el default es 20.
    """
    UserFactory.create_batch(25)

    default_page = admin_client.get(USERS_URL).json()
    assert default_page["count"] == 26
    assert len(default_page["results"]) == 20
    assert default_page["next"] is not None
    assert default_page["previous"] is None

    paged = admin_client.get(USERS_URL, {"pageSize": 10}).json()
    assert paged["count"] == 26
    assert len(paged["results"]) == 10
    assert paged["next"] is not None and "page=2" in paged["next"]
    assert paged["previous"] is None

    page2 = admin_client.get(USERS_URL, {"pageSize": 10, "page": 2}).json()
    assert len(page2["results"]) == 10
    assert page2["previous"] is not None and page2["next"] is not None

    # Página fuera de rango -> 404 NOT_FOUND del contrato (DRF NotFound);
    # está documentado en openapi: "Recurso inexistente (incluye página de
    # paginación fuera de rango)".
    fuera = admin_client.get(USERS_URL, {"pageSize": 10, "page": 9})
    assert fuera.status_code == 404
    assert fuera.json()["code"] == "NOT_FOUND"


def test_users_paginated_busqueda_conserva_forma(
    admin_client: APIClient, examiner_user: User
) -> None:
    """La búsqueda `?search=` se combina con la paginación (forma estable)."""
    response = admin_client.get(USERS_URL, {"search": examiner_user.username})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"count", "next", "previous", "results"}
    assert body["count"] == 1
    assert body["results"][0]["username"] == examiner_user.username
