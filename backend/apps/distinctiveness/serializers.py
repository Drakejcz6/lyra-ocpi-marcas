"""Serializador de distintividad (contrato `DistinctivenessResult` del frontend)."""

from rest_framework import serializers

from apps.distinctiveness.models import DistinctivenessLevel, DistinctivenessResult


class DistinctivenessSerializer(serializers.ModelSerializer):
    """Forma exacta de `DistinctivenessResult` (sin id, según el contrato)."""

    level = serializers.ChoiceField(choices=DistinctivenessLevel.choices)
    isGeneric = serializers.BooleanField(source="is_generic")
    isDescriptive = serializers.BooleanField(source="is_descriptive")
    isLackingDistinctiveness = serializers.BooleanField(source="is_lacking")
    confidence = serializers.FloatField()
    explanation = serializers.CharField()
    normativeReference = serializers.CharField(source="normative_reference")
    suggestions = serializers.JSONField()

    class Meta:
        model = DistinctivenessResult
        fields = (
            "level",
            "isGeneric",
            "isDescriptive",
            "isLackingDistinctiveness",
            "confidence",
            "explanation",
            "normativeReference",
            "suggestions",
        )
