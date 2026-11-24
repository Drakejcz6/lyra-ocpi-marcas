"""Serializadores de decisiones: payload DecisionPayload del frontend."""

from rest_framework import serializers

DECISION_CHOICES = ("accept", "correct", "reject")
MIN_JUSTIFICATION_LENGTH = 20
JUSTIFICATION_REQUIRED_MESSAGE = (
    "La justificación es obligatoria (mínimo 20 caracteres) para corregir o rechazar."
)


class DecisionInputSerializer(serializers.Serializer):
    """Cuerpo de POST /api/v1/exams/{id}/decision (contrato `DecisionPayload`)."""

    decision = serializers.ChoiceField(choices=list(DECISION_CHOICES))
    justification = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=False, default=""
    )
    # Entrada en snake_case: el parser camelCase ya normalizó correctedData.
    corrected_data = serializers.JSONField(required=False, allow_null=True)

    def validate(self, attrs: dict) -> dict:
        """Regla 2: CORRECT/REJECT exigen justificación de al menos 20 caracteres."""
        decision = attrs.get("decision", "")
        justification = attrs.get("justification", "") or ""
        if (
            decision in ("correct", "reject")
            and len(justification.strip()) < MIN_JUSTIFICATION_LENGTH
        ):
            raise serializers.ValidationError({"justification": JUSTIFICATION_REQUIRED_MESSAGE})
        return attrs
