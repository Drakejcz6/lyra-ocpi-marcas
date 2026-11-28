"""Pruebas de throttling de autenticación (hallazgo P2.1).

Límites del contrato (README §16.1): login 5/min, refresh 10/min por cliente
(ident = IP real tras NUM_PROXIES). El brute-force de credenciales queda
acotado a la capa HTTP además del lockout implícito de Argon2.
"""

import pytest
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.tests.throttle_helpers import rates

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"


@freeze_time("2026-02-01 10:00:00")
def test_login_throttled_after_5_attempts(api_client: APIClient, examiner_user: User) -> None:
    """El 6.º intento de login en la misma ventana de 1 min -> 429.

    Los 5 primeros intentos consumen la cuota (fallan con 401, sin generar
    eventos de auditoría); el 6.º la agota: Throttled del contrato con
    mensaje legible. freezegun fija la ventana temporal de la corrida.
    """
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])
    credenciales = {"username": examiner_user.username, "password": "mala-clave"}

    with rates(login="5/min"):
        codes = [
            api_client.post(LOGIN_URL, credenciales, format="json").status_code for _ in range(5)
        ]
        assert codes == [401, 401, 401, 401, 401]

        sexto = api_client.post(LOGIN_URL, credenciales, format="json")
    assert sexto.status_code == 429
    body = sexto.json()
    assert body["message"]
    assert body["code"]  # envelope uniforme {code, message}


@freeze_time("2026-02-01 10:30:00")
def test_login_throttled_por_cliente_no_por_credencial(
    api_client: APIClient, examiner_user: User
) -> None:
    """La cuota es por cliente: tras agotarla, ni credenciales válidas pasan."""
    examiner_user.set_password("OcpiExamen#2025")
    examiner_user.save(update_fields=["password"])

    with rates(login="2/min"):
        for _ in range(2):
            response = api_client.post(
                LOGIN_URL,
                {"username": examiner_user.username, "password": "mala-clave"},
                format="json",
            )
            assert response.status_code == 401
        validas = api_client.post(
            LOGIN_URL,
            {"username": examiner_user.username, "password": "OcpiExamen#2025"},
            format="json",
        )
    assert validas.status_code == 429


def test_refresh_throttled_after_10_attempts(api_client: APIClient) -> None:
    """El 11.º refresh en la ventana -> 429 (rotación con blacklist no es gratis)."""
    with rates(refresh="10/min"):
        for _ in range(10):
            response = api_client.post(REFRESH_URL, {"refresh": "token-invalido"}, format="json")
            assert response.status_code == 401
        onceavo = api_client.post(REFRESH_URL, {"refresh": "token-invalido"}, format="json")
    assert onceavo.status_code == 429
