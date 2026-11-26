"""Serializadores de la validación de poder (contrato `PowerValidation`)."""

from rest_framework import serializers

from apps.documents.models import PowerValidation


class PowerFieldsSerializer(serializers.Serializer):
    """Forma exacta de `PowerValidationFields` (dict del JSONField `fields`)."""

    holderName = serializers.CharField(source="holder_name")
    representativeName = serializers.CharField(source="representative_name")
    powerNumber = serializers.CharField(source="power_number")
    powerDate = serializers.CharField(source="power_date", allow_null=True)
    validUntil = serializers.CharField(source="valid_until", allow_null=True)


class PowerIssueSerializer(serializers.Serializer):
    """Forma exacta de `PowerIssue` (elemento de la lista `issues`)."""

    field = serializers.CharField()
    message = serializers.CharField()
    severity = serializers.ChoiceField(choices=("ERROR", "WARNING"))


class OcrBoundingBoxSerializer(serializers.Serializer):
    """Forma exacta de `OcrBoundingBox` (elemento de `boundingBoxes`)."""

    field = serializers.CharField()
    label = serializers.CharField()
    x = serializers.FloatField()
    y = serializers.FloatField()
    width = serializers.FloatField()
    height = serializers.FloatField()
    confidence = serializers.FloatField()


class PowerValidationSerializer(serializers.ModelSerializer):
    """Forma exacta de `PowerValidation` (sin id, según el contrato)."""

    documentName = serializers.CharField(source="document_name")
    documentUrl = serializers.SerializerMethodField()
    ocrText = serializers.CharField(source="ocr_text")
    fields = PowerFieldsSerializer()
    issues = PowerIssueSerializer(many=True)
    boundingBoxes = OcrBoundingBoxSerializer(source="bounding_boxes", many=True)
    ocrConfidence = serializers.FloatField(source="ocr_confidence")

    class Meta:
        model = PowerValidation
        fields = (
            "documentName",
            "documentUrl",
            "ocrText",
            "fields",
            "issues",
            "boundingBoxes",
            "ocrConfidence",
        )

    def get_documentUrl(self, obj: PowerValidation) -> str:
        """URL absoluta del documento o '' si no hay archivo persistido."""
        if not obj.document:
            return ""
        try:
            url: str = obj.document.url
        except (ValueError, AttributeError):
            return ""
        request = self.context.get("request")
        if request is None:
            return url
        absolute: str = request.build_absolute_uri(url)
        return absolute
