"""Pruebas de autenticación: login, refresh con rotación, logout y /me."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"
ME_URL = "/api/v1/me"

USER_CONTRACT_KEYS = {
    "id",
    "username",
    "firstName",
    "lastName",
    "email",
    "role",
    "isActive",
    "lastLoginAt",
    "createdAt",
}


def test_login_ok_devuelve_claves_camel_case(api_client: APIClient, examiner_user: User) -> None:
    """POST /auth/login con credenciales válidas -> access/refresh/user camelCase."""
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])

    response = api_client.post(
        LOGIN_URL,
        {"username": examiner_user.username, "password": "OcpiExamen#2025"},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access", "refresh", "user"}
    assert body["access"] and body["refresh"]
    assert set(body["user"]) == USER_CONTRACT_KEYS
    assert body["user"]["username"] == examiner_user.username
    assert body["user"]["role"] == "EXAMINER"
    assert body["user"]["isActive"] is True
    assert body["user"]["firstName"] == examiner_user.first_name


def test_login_invalido_401_formato_contrato(api_client: APIClient, examiner_user: User) -> None:
    """POST /auth/login con contraseña errónea -> 401 {code: UNAUTHORIZED}."""
    response = api_client.post(
        LOGIN_URL, {"username": examiner_user.username, "password": "incorrecta"}, format="json"
    )
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "UNAUTHORIZED"
    assert body["message"]


def test_login_usuario_inactivo_401(api_client: APIClient, examiner_user: User) -> None:
    """Un usuario desactivado no puede iniciar sesión."""
    examiner_user.is_active = False
    examiner_user.save(update_fields=["is_active"])
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])
    response = api_client.post(
        LOGIN_URL,
        {"username": examiner_user.username, "password": "OcpiExamen#2025"},
        format="json",
    )
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_refresh_rota_y_blacklistea_el_token_anterior(
    api_client: APIClient, examiner_user: User
) -> None:
    """Segundo uso del mismo refresh tras la rotación -> 401 UNAUTHORIZED."""
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])
    login = api_client.post(
        LOGIN_URL,
        {"username": examiner_user.username, "password": "OcpiExamen#2025"},
        format="json",
    ).json()
    refresh_original = login["refresh"]

    first = api_client.post(REFRESH_URL, {"refresh": refresh_original}, format="json")
    assert first.status_code == 200
    assert first.json()["access"]
    assert first.json().get("refresh")  # rotación: llega un refresh nuevo

    second = api_client.post(REFRESH_URL, {"refresh": refresh_original}, format="json")
    assert second.status_code == 401
    assert second.json()["code"] == "UNAUTHORIZED"


def test_refresh_con_token_invalido_401(api_client: APIClient) -> None:
    """Refresh con cadena arbitraria -> 401 {code: UNAUTHORIZED}."""
    response = api_client.post(REFRESH_URL, {"refresh": "no-es-un-token"}, format="json")
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_logout_devuelve_204_y_blacklista(api_client: APIClient, examiner_user: User) -> None:
    """POST /auth/logout -> 204; el refresh enviado queda inutilizable."""
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])
    login = api_client.post(
        LOGIN_URL,
        {"username": examiner_user.username, "password": "OcpiExamen#2025"},
        format="json",
    ).json()

    api_client.force_authenticate(user=examiner_user)
    logout = api_client.post(LOGOUT_URL, {"refresh": login["refresh"]}, format="json")
    assert logout.status_code == 204

    reused = api_client.post(REFRESH_URL, {"refresh": login["refresh"]}, format="json")
    assert reused.status_code == 401


def test_logout_sin_refresh_igual_204(api_client: APIClient, examiner_user: User) -> None:
    """Logout sin cuerpo -> 204 siempre (el cliente descarta los tokens)."""
    client = api_client
    client.force_authenticate(user=examiner_user)
    assert client.post(LOGOUT_URL, {}, format="json").status_code == 204


def test_me_devuelve_usuario_autenticado(examiner_client: APIClient, examiner_user: User) -> None:
    """GET /me -> contrato User del propio usuario."""
    response = examiner_client.get(ME_URL)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(examiner_user.pk)
    assert body["username"] == examiner_user.username
    assert body["role"] == "EXAMINER"


def test_me_sin_token_401(api_client: APIClient) -> None:
    """GET /me sin autenticación -> 401 {code: UNAUTHORIZED}."""
    response = api_client.get(ME_URL)
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "username,password,code",
    [
        ("", "OcpiExamen#2025", "VALIDATION"),
        ("examiner_t", "", "VALIDATION"),
    ],
)
def test_login_payload_invalido_400(
    api_client: APIClient, examiner_user: User, username: str, password: str, code: str
) -> None:
    """Cuerpo incompleto del login -> 400 VALIDATION."""
    response = api_client.post(
        LOGIN_URL, {"username": username, "password": password}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == code
