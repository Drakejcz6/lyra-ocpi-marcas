"""Serializadores de la validación de Niza (contrato del frontend)."""

import hashlib

from rest_framework import serializers

from apps.niza.models import NizaValidation


class NizaItemSerializer(serializers.Serializer):
    """Forma exacta de `NizaItem` (elemento de la lista `items`).

    Opera sobre dicts del JSONField: las claves internas son snake_case y
    los nombres de campo camelCase (el renderer los deja intactos).
    """

    id = serializers.SerializerMethodField()
    term = serializers.CharField()
    currentClass = serializers.IntegerField(source="current_class")
    suggestedClass = serializers.IntegerField(source="suggested_class")
    confidence = serializers.FloatField()
    isValid = serializers.BooleanField(source="is_valid")
    observation = serializers.CharField(required=False, allow_blank=True)

    def get_id(self, obj: dict) -> str:
        """Identificador estable derivado del término (contrato: string)."""
        term = str(obj.get("term", ""))
        digest = hashlib.sha256(term.encode("utf-8")).hexdigest()[:12]
        return f"item-{digest}"


class NizaValidationSerializer(serializers.ModelSerializer):
    """Forma exacta de `NizaValidation` (sin id, según el contrato)."""

    items = serializers.ListSerializer(child=NizaItemSerializer())
    overallConfidence = serializers.FloatField(source="overall_confidence")
    allValid = serializers.SerializerMethodField()
    summary = serializers.CharField()

    class Meta:
        model = NizaValidation
        fields = ("items", "overallConfidence", "allValid", "summary")

    def get_allValid(self, obj: NizaValidation) -> bool:
        """Todos los términos están correctamente clasificados."""
        return all(bool(item.get("is_valid")) for item in (obj.items or []))
