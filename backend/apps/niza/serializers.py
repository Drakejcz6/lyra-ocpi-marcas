"""Serializadores de la validación de Niza (contrato del frontend)."""

from rest_framework import serializers

from apps.niza.models import NizaValidation, NizaValidationItem


class NizaItemSerializer(serializers.ModelSerializer):
    """Forma exacta de `NizaItem` + campos nuevos de override humano.

    Campos legacy (contrato original): id, term, currentClass, suggestedClass,
    confidence, isValid, observation.
    Campos nuevos (opcionales en frontend): effectiveClass, hasHumanOverride,
    humanSuggestedClass, humanObservation.
    """

    id = serializers.UUIDField(read_only=True)
    currentClass = serializers.IntegerField(
        source="current_class", allow_null=True, required=False, default=None
    )
    suggestedClass = serializers.IntegerField(
        source="suggested_class", allow_null=True, required=False, default=None
    )
    confidence = serializers.FloatField(default=0.0)
    isValid = serializers.BooleanField(source="is_valid", default=False)
    observation = serializers.CharField(allow_blank=True, required=False, default="")

    # Override humano (nuevo)
    effectiveClass = serializers.SerializerMethodField()
    hasHumanOverride = serializers.BooleanField(source="has_human_override", read_only=True)
    humanSuggestedClass = serializers.IntegerField(
        source="human_suggested_class", allow_null=True, required=False, default=None
    )
    humanObservation = serializers.CharField(
        source="human_observation", allow_blank=True, required=False, default=""
    )

    class Meta:
        model = NizaValidationItem
        fields = (
            "id",
            "term",
            "currentClass",
            "suggestedClass",
            "confidence",
            "isValid",
            "observation",
            "effectiveClass",
            "hasHumanOverride",
            "humanSuggestedClass",
            "humanObservation",
        )

    def get_effectiveClass(self, obj: NizaValidationItem) -> int | None:
        return obj.effective_class


class NizaValidationSerializer(serializers.ModelSerializer):
    """Forma exacta de `NizaValidation` + estado y trazabilidad."""

    items = NizaItemSerializer(many=True, read_only=True)
    overallConfidence = serializers.FloatField(source="overall_confidence")
    allValid = serializers.SerializerMethodField()
    summary = serializers.CharField()
    runNumber = serializers.IntegerField(source="run_number", read_only=True)
    status = serializers.CharField(read_only=True)
    editionYear = serializers.IntegerField(source="edition.year", read_only=True)
    modelName = serializers.CharField(source="model_name", read_only=True)
    promptVersion = serializers.CharField(source="prompt_version", read_only=True)
    reviewedAt = serializers.DateTimeField(source="reviewed_at", read_only=True)

    class Meta:
        model = NizaValidation
        fields = (
            "items",
            "overallConfidence",
            "allValid",
            "summary",
            "runNumber",
            "status",
            "editionYear",
            "modelName",
            "promptVersion",
            "reviewedAt",
        )

    def get_allValid(self, obj: NizaValidation) -> bool:
        """True solo si hay ítems y todos son válidos según la IA.

        `all([])` devuelve True: un dictamen sin ítems NO debe considerarse
        'todo válido'. `obj.items.all()` se sirve de la caché de prefetch.
        """
        items = list(obj.items.all())
        return bool(items) and all(item.is_valid for item in items)
