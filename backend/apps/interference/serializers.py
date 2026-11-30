"""Serializador de interferencias (contrato `Interference` del frontend)."""

from rest_framework import serializers

from apps.interference.models import Interference, InterferenceSource


class InterferenceSerializer(serializers.ModelSerializer):
    """Forma exacta de `Interference`: claves camelCase explícitas."""

    id = serializers.SerializerMethodField()
    trademarkName = serializers.CharField(source="trademark_name")
    holder = serializers.CharField()
    nizaClass = serializers.IntegerField(source="niza_class")
    similarityTypes = serializers.JSONField(source="similarity_types")
    score = serializers.FloatField()
    explanation = serializers.CharField()
    source = serializers.ChoiceField(choices=InterferenceSource.choices)
    registrationNumber = serializers.CharField(
        source="registration_number", required=False, allow_blank=True
    )
    visualSimilarityUrl = serializers.SerializerMethodField()
    # ── Scores individuales por enfoque (0-100) ──
    # Nullable: null significa "el motor no calculó ese enfoque para el
    # ítem" (ref sin imagen, etc.) o "persistido antes de la migración".
    # El frontend los usa para ordenar cada pestaña por su criterio; si
    # son null, cae al `score` fusionado (`sortByFocus` en
    # interferences-tab.tsx).
    visualScore = serializers.FloatField(
        source="visual_score",
        required=False,
        allow_null=True,
    )
    phoneticScore = serializers.FloatField(
        source="phonetic_score",
        required=False,
        allow_null=True,
    )
    semanticScore = serializers.FloatField(
        source="semantic_score",
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Interference
        fields = (
            "id",
            "trademarkName",
            "holder",
            "nizaClass",
            "similarityTypes",
            "score",
            "explanation",
            "source",
            "registrationNumber",
            "visualSimilarityUrl",
            "visualScore",
            "phoneticScore",
            "semanticScore",
        )

    def get_id(self, obj: Interference) -> str:
        """Identificador UUID como string (contrato: id string)."""
        return str(obj.pk)

    def get_visualSimilarityUrl(self, obj: Interference) -> str | None:
        """'' (sin imagen) se expone como null según el contrato."""
        return obj.visual_similarity_url or None
