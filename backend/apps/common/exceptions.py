"""Manejo centralizado de errores con el formato del frontend:

    {code, message, details?}

Los `code` coinciden con ApiErrorCode del frontend:
UNAUTHORIZED | FORBIDDEN | NOT_FOUND | VALIDATION | CONFLICT | SERVER | ...
"""

import logging
from typing import Any

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("ocpi.errors")


class ApiError(Exception):
    """Error de negocio con formato de contrato; úsalo en services y views."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def business_conflict(message: str, reason: str, status_code: int = 409) -> ApiError:
    """Atajo para conflictos de reglas de negocio (409 CONFLICT + reason)."""
    return ApiError(
        code="CONFLICT", message=message, status_code=status_code, details={"reason": reason}
    )


def _first_message(detail: Any) -> str:
    """Extrae un mensaje legible en español del primer error de DRF."""
    if isinstance(detail, (list, tuple)) and detail:
        return _first_message(detail[0])
    if isinstance(detail, dict):
        for key, value in detail.items():
            return f"{key}: {_first_message(value)}"
    if isinstance(detail, str):
        return detail
    return "Datos inválidos."


def api_exception_handler(exc: Exception, context: dict) -> Response | None:
    """Handler global de DRF: normaliza TODO error al formato del contrato."""
    response = drf_exception_handler(exc, context)

    if isinstance(exc, ApiError):
        body: dict = {"code": exc.code, "message": exc.message}
        if exc.details is not None:
            body["details"] = exc.details
        return Response(body, status=exc.status_code)

    if response is not None:
        code_by_status = {
            400: "VALIDATION",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            422: "VALIDATION",
            429: "SERVER",
        }
        status_code = response.status_code
        if isinstance(exc, drf_exceptions.ValidationError):
            message = _first_message(exc.detail)
            code = "VALIDATION"
        elif isinstance(exc, Http404):
            message = "Recurso no encontrado."
            code = "NOT_FOUND"
        elif isinstance(exc, (PermissionDenied, drf_exceptions.PermissionDenied)):
            message = "No tiene permisos para realizar esta acción."
            code = "FORBIDDEN"
        elif isinstance(exc, drf_exceptions.NotAuthenticated):
            message = "Autenticación requerida."
            code = "UNAUTHORIZED"
        elif isinstance(exc, drf_exceptions.AuthenticationFailed):
            # simplejwt levanta AuthenticationFailed con detail como DICT
            # {'detail': 'Token is invalid', 'code': 'token_not_valid'}: el
            # contrato exige message STRING (schemathesis detectó el objeto).
            message = _first_message(getattr(exc, "detail", "")) or "Credenciales inválidas."
            code = "UNAUTHORIZED"
        elif isinstance(exc, drf_exceptions.Throttled):
            message = "Demasiadas solicitudes. Espere unos segundos e intente nuevamente."
            code = "SERVER"
        elif isinstance(exc, drf_exceptions.MethodNotAllowed):
            message = "Método no permitido para este recurso."
            code = "VALIDATION"
        elif isinstance(exc, drf_exceptions.APIException):
            message = _first_message(getattr(exc, "detail", ""))
            code = code_by_status.get(status_code, "SERVER")
        else:
            message = "Solicitud inválida."
            code = code_by_status.get(status_code, "SERVER")

        details = getattr(exc, "detail", None)
        body = {"code": code, "message": message}
        if details and code == "VALIDATION":
            body["details"] = details
        response.data = body
        return response

    # Error no controlado: registrar y devolver formato uniforme.
    logger.exception("Error interno no controlado")
    return Response(
        {
            "code": "SERVER",
            "message": "Error interno del servidor. Contacte al administrador.",
        },
        status=500,
    )
