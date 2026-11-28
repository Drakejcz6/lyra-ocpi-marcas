"""Middleware de contexto de petición para auditoría.

Guarda la HttpRequest activa en un ContextVar para que los services (que no
reciben la petición como argumento) puedan registrar IP y user-agent en los
AuditEvent, manteniendo la firma de services limpia.
"""

from contextvars import ContextVar, Token
from typing import Any

from django.http import HttpRequest

_request_ctx: ContextVar[HttpRequest | None] = ContextVar("ocpi_request", default=None)


def get_current_request() -> HttpRequest | None:
    """Devuelve la petición activa (o None fuera del ciclo request/response)."""
    return _request_ctx.get()


class RequestContextMiddleware:
    """Almacena la petición actual durante el ciclo de vida del request."""

    def __init__(self, get_response: Any) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> Any:
        token: Token = _request_ctx.set(request)
        try:
            return self.get_response(request)
        finally:
            _request_ctx.reset(token)


def get_client_ip(request: HttpRequest) -> str | None:
    """IP real del cliente considerando X-Forwarded-For (nginx en la intranet)."""
    forwarded: str = str(request.META.get("HTTP_X_FORWARDED_FOR", ""))
    if forwarded:
        return forwarded.split(",")[0].strip()
    remote_addr: str | None = request.META.get("REMOTE_ADDR")
    return remote_addr


def get_user_agent(request: HttpRequest) -> str:
    """User-Agent acotado a 512 caracteres para almacenamiento estable."""
    return (request.META.get("HTTP_USER_AGENT", "") or "")[:512]
