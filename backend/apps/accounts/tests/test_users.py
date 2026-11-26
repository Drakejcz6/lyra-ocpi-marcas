"""Pruebas del CRUD de usuarios (solo ADMIN) y búsqueda ?search=."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

USERS_URL = "/api/v1/users"


def test_listar_usuarios_paginado(admin_client: APIClient) -> None:
    """GET /users (ADMIN) -> Paginated {count, next, previous, results}."""
    response = admin_client.get(USERS_URL)
    assert response.status_code == 200
    body = response.json()
    assert {"count", "next", "previous", "results"} <= set(body)
    assert body["count"] >= 1
    assert all("firstName" in item for item in body["results"])


def test_buscar_usuarios_por_search(admin_client: APIClient, examiner_user: User) -> None:
    """GET /users?search= filtra por username/email/nombre."""
    response = admin_client.get(USERS_URL, {"search": examiner_user.username})
    assert response.status_code == 200
    results = response.json()["results"]
    assert any(item["username"] == examiner_user.username for item in results)
    assert all(examiner_user.username in str(item) for item in results)


def test_crear_usuario_admin(admin_client: APIClient) -> None:
    """POST /users con payload camelCase -> 201 y usuario persistido."""
    payload = {
        "username": "nuevo_examinador",
        "firstName": "Nuevo",
        "lastName": "Examinador",
        "email": "nuevo_examinador@ocpi.cu",
        "role": "EXAMINER",
        "password": "ClaveSegura#2025",
        "isActive": True,
    }
    response = admin_client.post(USERS_URL, payload, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "nuevo_examinador"
    assert body["firstName"] == "Nuevo"
    assert body["role"] == "EXAMINER"
    user = User.objects.get(username="nuevo_examinador")
    assert user.check_password("ClaveSegura#2025")


def test_crear_usuario_sin_password_400(admin_client: APIClient) -> None:
    """POST /users sin password -> 400 VALIDATION."""
    payload = {
        "username": "sin_clave",
        "firstName": "Sin",
        "lastName": "Clave",
        "email": "sin_clave@ocpi.cu",
        "role": "EXAMINER",
    }
    response = admin_client.post(USERS_URL, payload, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION"


def test_crear_usuario_rol_invalido_400(admin_client: APIClient) -> None:
    """POST /users con rol inexistente -> 400 VALIDATION."""
    payload = {
        "username": "rol_malo",
        "firstName": "Rol",
        "lastName": "Malo",
        "email": "rol_malo@ocpi.cu",
        "role": "JEDI",
        "password": "ClaveSegura#2025",
    }
    response = admin_client.post(USERS_URL, payload, format="json")
    assert response.status_code == 400


def test_patch_usuario(admin_client: APIClient, examiner_user: User) -> None:
    """PATCH /users/{id} actualiza rol y nombres (camelCase)."""
    response = admin_client.patch(
        f"{USERS_URL}/{examiner_user.pk}",
        {"firstName": "Editado", "role": "SUPERVISOR"},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["firstName"] == "Editado"
    assert body["role"] == "SUPERVISOR"
    examiner_user.refresh_from_db()
    assert examiner_user.role == "SUPERVISOR"


def test_delete_usuario_es_soft(admin_client: APIClient, examiner_user: User) -> None:
    """DELETE /users/{id} -> 204 y is_active=False (no borra la fila)."""
    response = admin_client.delete(f"{USERS_URL}/{examiner_user.pk}")
    assert response.status_code == 204
    examiner_user.refresh_from_db()
    assert examiner_user.is_active is False
    assert User.objects.filter(pk=examiner_user.pk).exists()


@pytest.mark.parametrize("client_fixture", ["examiner_client", "supervisor_client"])
def test_crud_usuarios_prohibido_para_no_admin(
    client_fixture: str, request: pytest.FixtureRequest
) -> None:
    """EXAMINER y SUPERVISOR reciben 403 {code: FORBIDDEN} en /users."""
    client: APIClient = request.getfixturevalue(client_fixture)
    listing = client.get(USERS_URL)
    assert listing.status_code == 403
    assert listing.json()["code"] == "FORBIDDEN"

    creating = client.post(
        USERS_URL,
        {"username": "intruso", "email": "intruso@ocpi.cu", "role": "ADMIN", "password": "x"},
        format="json",
    )
    assert creating.status_code == 403


def test_usuario_inactivo_no_aparece_en_login(admin_client: APIClient, examiner_user: User) -> None:
    """El soft-delete impide autenticarse de nuevo con credenciales válidas."""
    admin_client.delete(f"{USERS_URL}/{examiner_user.pk}")
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])
    from rest_framework.test import APIClient

    response = APIClient().post(
        "/api/v1/auth/login",
        {"username": examiner_user.username, "password": "OcpiExamen#2025"},
        format="json",
    )
    assert response.status_code == 401
