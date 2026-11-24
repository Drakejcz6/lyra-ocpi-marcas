"""Serializadores de cuentas: contrato User/Login del frontend."""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.accounts.models import Role, User


class UserSerializer(serializers.ModelSerializer):
    """Lectura del contrato `User` (camelCase exacto del frontend)."""

    firstName = serializers.CharField(source="first_name")
    lastName = serializers.CharField(source="last_name")
    isActive = serializers.BooleanField(source="is_active")
    lastLoginAt = serializers.DateTimeField(source="last_login", allow_null=True)
    createdAt = serializers.DateTimeField(source="date_joined")

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "firstName",
            "lastName",
            "email",
            "role",
            "isActive",
            "lastLoginAt",
            "createdAt",
        )
        read_only_fields = fields


class UserWriteSerializer(serializers.ModelSerializer):
    """Creación/actualización de usuarios (solo ADMIN).

    Los nombres de entrada son snake_case porque el parser camelCase del
    sistema ya convierte el JSON de entrada (firstName -> first_name); la
    respuesta se re-cameliza en el renderer (first_name -> firstName).
    """

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    is_active = serializers.BooleanField(required=False, default=True)
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "role", "password", "is_active")

    def validate_role(self, value: str) -> str:
        valid = {Role.EXAMINER, Role.SUPERVISOR, Role.ADMIN}
        if value not in valid:
            raise serializers.ValidationError("Rol inválido. Use EXAMINER, SUPERVISOR o ADMIN.")
        return value

    def validate_password(self, value: str) -> str:
        if value:
            validate_password(value)
        return value

    def validate(self, attrs: dict) -> dict:
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError(
                {"password": "La contraseña es obligatoria al crear un usuario."}
            )
        return attrs


class LoginSerializer(serializers.Serializer):
    """Cuerpo de POST /auth/login."""

    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, style={"input_type": "password"})
