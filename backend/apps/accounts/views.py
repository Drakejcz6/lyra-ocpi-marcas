"""Vistas de cuentas: login/refresh/logout/me y CRUD de usuarios (ADMIN)."""

import contextlib

from django.contrib.auth import authenticate
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.models import User
from apps.accounts.selectors import list_users
from apps.accounts.serializers import LoginSerializer, UserSerializer, UserWriteSerializer
from apps.accounts.services import create_user, deactivate_user, update_user
from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import ApiError
from apps.common.pagination import DefaultPagination
from apps.common.permissions import IsAdmin


class LoginView(APIView):
    """POST /api/v1/auth/login -> {access, refresh, user}."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginSerializer,
        responses={
            200: inline_serializer(
                "LoginResponse",
                {
                    "access": serializers.CharField(),
                    "refresh": serializers.CharField(),
                    "user": UserSerializer(),
                },
            ),
            401: OpenApiResponse(description="Credenciales inválidas."),
        },
        auth=[],
    )
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None or not user.is_active:
            raise ApiError(
                code="UNAUTHORIZED",
                message="Usuario o contraseña incorrectos.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        refresh = RefreshToken.for_user(user)
        record_audit_event(
            action=AuditAction.LOGIN,
            resource_type="user",
            resource_id=str(user.pk),
            actor=user,
            target=user.username,
            payload={"via": "password"},
        )
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
            }
        )


class RefreshView(TokenRefreshView):
    """POST /api/v1/auth/refresh {refresh} -> {access} (con rotación y blacklist)."""

    # TokenViewBase (simplejwt) infiere `permission_classes = ()` -> tuple[()];
    # la invarianza de mypy rechaza la tupla no vacía del hijo (limitación
    # conocida del ecosistema simplejwt/django-stubs; en runtime DRF acepta
    # cualquier secuencia).
    permission_classes = (AllowAny,)  # type: ignore[assignment]
    authentication_classes = ()
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "refresh"


@extend_schema(
    request=inline_serializer("LogoutRequest", {"refresh": serializers.CharField(required=False)}),
    responses={204: OpenApiResponse(description="Sesión cerrada.")},
)
class LogoutView(APIView):
    """POST /api/v1/auth/logout - blacklista el refresh si se envía; siempre 204."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        refresh = request.data.get("refresh") if isinstance(request.data, dict) else None
        if refresh:
            with contextlib.suppress(TokenError):
                # Token inválido/expirado: la sesión cliente ya no es usable.
                RefreshToken(refresh).blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(responses=UserSerializer)
class MeView(APIView):
    """GET /api/v1/me -> User autenticado."""

    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    """CRUD /api/v1/users (solo ADMIN). DELETE = desactivación segura.

    Contrato de listado (hallazgo P2.12): `Paginated<User>` con la misma
    forma que exams/audit ({count, next, previous, results}, parámetros
    `page`/`pageSize` de `DefaultPagination`). Hoy la paginación llegaba del
    default global de DRF; se declara EXPLÍCITA en la vista para que el
    contrato no dependa de un accidente de configuración y quede claro qué
    endpoint es paginado y cuál no (model-versions, p. ej., no lo es).
    """

    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    pagination_class = DefaultPagination
    lookup_field = "id"

    def get_queryset(self):  # type: ignore[no-untyped-def]
        return list_users(search=self.request.query_params.get("search", ""))

    def get_serializer_class(self):  # type: ignore[no-untyped-def]
        if self.action in ("create", "update", "partial_update"):
            return UserWriteSerializer
        return UserSerializer

    def create(self, request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        """Crea y responde con el contrato User (id, createdAt, etc.)."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        out = UserSerializer(serializer.instance, context=self.get_serializer_context())
        headers = self.get_success_headers(out.data)
        return Response(out.data, status=status.HTTP_201_CREATED, headers=headers)

    def update(self, request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        """Actualiza y responde con el contrato User."""
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        out = UserSerializer(serializer.instance, context=self.get_serializer_context())
        return Response(out.data)

    def perform_create(self, serializer) -> None:  # type: ignore[no-untyped-def]
        user = create_user(data=self.request.data)
        record_audit_event(
            action=AuditAction.USER_CREATED,
            resource_type="user",
            resource_id=str(user.pk),
            actor=self.request.user,
            target=user.username,
            payload={"role": user.role},
        )
        serializer.instance = user

    def perform_update(self, serializer) -> None:  # type: ignore[no-untyped-def]
        user = update_user(user=serializer.instance, data=self.request.data)
        record_audit_event(
            action=AuditAction.USER_UPDATED,
            resource_type="user",
            resource_id=str(user.pk),
            actor=self.request.user,
            target=user.username,
            payload={"fields": list(self.request.data.keys())},
        )
        serializer.instance = user

    def perform_destroy(self, instance: User) -> None:
        deactivate_user(user=instance)
        record_audit_event(
            action=AuditAction.USER_DELETED,
            resource_type="user",
            resource_id=str(instance.pk),
            actor=self.request.user,
            target=instance.username,
            payload={"softDelete": True},
        )
