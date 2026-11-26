"""Serializadores del dictamen (contrato `DraftDictamen` del frontend)."""

from rest_framework import serializers

from apps.dictamen.models import DraftDictamen, Recommendation


class DraftDictamenSerializer(serializers.ModelSerializer):
    """Forma exacta de `DraftDictamen` (salida de POST/PATCH)."""

    id = serializers.SerializerMethodField()
    examId = serializers.SerializerMethodField()
    version = serializers.IntegerField()
    confidence = serializers.FloatField()
    conclusion = serializers.CharField()
    legalBasis = serializers.ListField(child=serializers.CharField(), source="legal_basis")
    analysis = serializers.CharField()
    recommendation = serializers.ChoiceField(choices=Recommendation.choices)
    generatedAt = serializers.DateTimeField(source="generated_at")
    editedAt = serializers.DateTimeField(source="edited_at", allow_null=True)
    editedBy = serializers.SerializerMethodField()
    # Hallazgo P2.11 (aditivo): el congelamiento es visible para el frontend
    # para deshabilitar la edición del dictamen decidido (isFrozen).
    isFrozen = serializers.BooleanField(source="is_frozen")

    class Meta:
        model = DraftDictamen
        fields = (
            "id",
            "examId",
            "version",
            "confidence",
            "conclusion",
            "legalBasis",
            "analysis",
            "recommendation",
            "generatedAt",
            "editedAt",
            "editedBy",
            "isFrozen",
        )

    def get_id(self, obj: DraftDictamen) -> str:
        """Identificador UUID como string (contrato: id string)."""
        return str(obj.pk)

    def get_examId(self, obj: DraftDictamen) -> str:
        """Examen asociado (attname: sin consulta adicional)."""
        return str(obj.exam_id)

    def get_editedBy(self, obj: DraftDictamen) -> str | None:
        """Nombre de usuario del último editor humano o null."""
        return obj.edited_by.username if obj.edited_by else None


class DraftUpdateInputSerializer(serializers.Serializer):
    """Entrada del PATCH (contrato `DraftUpdatePayload`): todos los campos opcionales.

    El parser camelCase convierte `legalBasis` -> `legal_basis`; la fuente del
    campo apunta a la clave normalizada.
    """

    conclusion = serializers.CharField(required=False, allow_blank=True)
    # Entrada en snake_case: el parser camelCase ya normalizó legalBasis.
    legal_basis = serializers.ListField(child=serializers.CharField(), required=False)
    analysis = serializers.CharField(required=False, allow_blank=True)
    recommendation = serializers.ChoiceField(choices=Recommendation.choices, required=False)
