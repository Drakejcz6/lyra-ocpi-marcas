"""Serializadores de feedback: payload FeedbackPayload del frontend."""

from rest_framework import serializers

from apps.decisions.serializers import (
    DECISION_CHOICES,
    JUSTIFICATION_REQUIRED_MESSAGE,
    MIN_JUSTIFICATION_LENGTH,
)


class FeedbackInputSerializer(serializers.Serializer):
    """Cuerpo de POST /api/v1/exams/{id}/feedback (contrato `FeedbackPayload`)."""

    decision = serializers.ChoiceField(choices=list(DECISION_CHOICES))
    justification = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=False, default=""
    )
    # Entrada en snake_case (el parser camelCase ya normalizó aiOutput/humanDecision).
    ai_output = serializers.JSONField(required=True)
    human_decision = serializers.JSONField(required=True)

    def validate(self, attrs: dict) -> dict:
        """Misma regla que DecisionInputSerializer para correct/reject."""
        decision = attrs.get("decision", "")
        justification = attrs.get("justification", "") or ""
        if (
            decision in ("correct", "reject")
            and len(justification.strip()) < MIN_JUSTIFICATION_LENGTH
        ):
            raise serializers.ValidationError({"justification": JUSTIFICATION_REQUIRED_MESSAGE})
        return attrs
