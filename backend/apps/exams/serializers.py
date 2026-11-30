"""Serializadores de exámenes: formas exactas del contrato TS (ExamSummary/ExamDetail)."""

from rest_framework import serializers

from apps.exams.models import (
    Applicant,
    Exam,
    ExamDocumentType,
    ExamProduct,
    ExamStatusEvent,
    Representative,
)


class ApplicantSerializer(serializers.ModelSerializer):
    """Contrato `Applicant` (PII descifrada al vuelo por el campo cifrado)."""

    taxId = serializers.CharField(source="tax_id")
    phone = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    email = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = Applicant
        fields = ("name", "taxId", "address", "country", "phone", "email")


class RepresentativeSerializer(serializers.ModelSerializer):
    """Contrato `Representative` (powerDate serializa 'YYYY-MM-DD')."""

    documentId = serializers.CharField(source="document_id")
    powerNumber = serializers.CharField(source="power_number")
    powerDate = serializers.DateField(source="power_date", allow_null=True)

    class Meta:
        model = Representative
        fields = ("name", "documentId", "firm", "powerNumber", "powerDate")


class ExamProductSerializer(serializers.ModelSerializer):
    """Contrato `ExamProduct`."""

    nizaClass = serializers.IntegerField(source="niza_class")

    class Meta:
        model = ExamProduct
        fields = ("term", "nizaClass")


class TrademarkSignSerializer(serializers.Serializer):
    """Contrato `TrademarkSign` construido desde campos dispersos del Exam."""

    name = serializers.SerializerMethodField()
    type = serializers.CharField(source="sign_type")
    figurativeUrl = serializers.SerializerMethodField(method_name="get_figurative_url")
    description = serializers.CharField(source="sign_description")

    def get_name(self, exam: Exam) -> str:
        return exam.trademark_name

    def get_figurative_url(self, exam: Exam) -> str | None:
        if not exam.sign_image:
            return None
        url: str = exam.sign_image.url
        request = self.context.get("request")
        if request is None:
            return url
        try:
            absolute: str = request.build_absolute_uri(url)
        except ValueError:
            return url
        return absolute


class ExamStatusEventSerializer(serializers.ModelSerializer):
    """Contrato `ExamStatusEvent`."""

    note = serializers.CharField(required=False)

    class Meta:
        model = ExamStatusEvent
        fields = ("status", "timestamp", "actor", "note")


class ExamSummarySerializer(serializers.ModelSerializer):
    """Contrato `ExamSummary` (fila de la lista de exámenes)."""

    fileNumber = serializers.CharField(source="file_number")
    trademarkName = serializers.CharField(source="trademark_name", allow_null=True)
    signType = serializers.CharField(source="sign_type")
    applicantName = serializers.SerializerMethodField(method_name="get_applicant_name")
    nizaClass = serializers.IntegerField(source="niza_class")
    aiConfidence = serializers.FloatField(source="ai_confidence", allow_null=True)
    filedAt = serializers.DateField(source="filed_at")
    updatedAt = serializers.DateTimeField(source="updated_at")
    assignedTo = serializers.SerializerMethodField(method_name="get_assigned_to")

    class Meta:
        model = Exam
        fields: tuple[str, ...] = (
            "id",
            "fileNumber",
            "trademarkName",
            "signType",
            "applicantName",
            "nizaClass",
            "status",
            "aiConfidence",
            "filedAt",
            "updatedAt",
            "assignedTo",
        )

    def get_applicant_name(self, exam: Exam) -> str:
        return exam.applicant.name

    def get_assigned_to(self, exam: Exam) -> str | None:
        user = exam.assigned_to
        return user.username if user is not None else None


class ExamDetailSerializer(ExamSummarySerializer):
    """Contrato `ExamDetail` (pestañas del panel de examen)."""

    sign = TrademarkSignSerializer(source="*")
    applicant = ApplicantSerializer()
    representative = RepresentativeSerializer(allow_null=True)
    products = ExamProductSerializer(source="products.all", many=True)
    notes = serializers.CharField(allow_null=True)
    lastAnalysisAt = serializers.DateTimeField(source="last_analysis_at", allow_null=True)
    history = serializers.SerializerMethodField()

    class Meta(ExamSummarySerializer.Meta):
        fields = ExamSummarySerializer.Meta.fields + (
            "sign",
            "applicant",
            "representative",
            "products",
            "notes",
            "lastAnalysisAt",
            "history",
        )

    def get_history(self, exam: Exam) -> list[dict]:
        events = exam.status_events.all().order_by("timestamp")
        history: list[dict] = ExamStatusEventSerializer(events, many=True).data
        return history


# =============================================================================
# Serializers de documentos del expediente (movidos desde views.py)
# =============================================================================


class ExamDocumentItemSerializer(serializers.Serializer):
    """Ítem del listado de documentos."""

    id = serializers.UUIDField()
    doc_type = serializers.ChoiceField(choices=ExamDocumentType.choices)
    filename = serializers.CharField()
    size = serializers.IntegerField(allow_null=True)
    checksum_sha256 = serializers.CharField()
    uploaded_at = serializers.DateTimeField()
    url = serializers.URLField()


class ExamDocumentListResponseSerializer(serializers.Serializer):
    """Contrato de respuesta del listado de documentos."""

    exam_id = serializers.UUIDField()
    count = serializers.IntegerField()
    items = ExamDocumentItemSerializer(many=True)


class ExamDocumentPowerMetadataSerializer(serializers.Serializer):
    """Metadata del poder que vive en Postgres (Representative)."""

    name = serializers.CharField()
    firm = serializers.CharField()
    power_number = serializers.CharField()
    power_date = serializers.DateField(allow_null=True)
    has_document_id = serializers.BooleanField()


class ExamDocumentFileInfoSerializer(serializers.Serializer):
    """Metadatos del archivo escaneado (ExamDocument + storage)."""

    id = serializers.UUIDField()
    filename = serializers.CharField()
    size = serializers.IntegerField(allow_null=True)
    checksum_sha256 = serializers.CharField()
    uploaded_at = serializers.DateTimeField()
    inline_url = serializers.URLField()
    download_url = serializers.URLField()


class ExamDocumentJsonResponseSerializer(serializers.Serializer):
    """Envelope unificado del modo ?format=json.

    - source = "both"     -> metadata + file.
    - source = "file"     -> solo archivo (CERTIFICATE sin metadata).
    - source = "database" -> solo metadata (POWER sin PDF).
    - source = "none"     -> ni archivo ni metadata.
    """

    exam_id = serializers.UUIDField()
    doc_type = serializers.ChoiceField(choices=ExamDocumentType.choices)
    source = serializers.ChoiceField(choices=["both", "file", "database", "none"])
    metadata = ExamDocumentPowerMetadataSerializer(allow_null=True)
    file = ExamDocumentFileInfoSerializer(allow_null=True)


# =============================================================================
# Contrato del resultado de IA: tab Distintividad (traza de decisión)
# =============================================================================


class ReasoningStepSerializer(serializers.Serializer):
    """Paso del razonamiento del modelo (traza auditable de la decisión)."""

    title = serializers.CharField(max_length=200)
    detail = serializers.CharField(max_length=2000)


class DistinctivenessCriterionSerializer(serializers.Serializer):
    """Criterio ponderado con veredicto y evidencia que lo sustenta."""

    key = serializers.CharField(max_length=64)
    label = serializers.CharField(max_length=200)
    impact = serializers.ChoiceField(choices=("STRENGTHENS", "WEAKENS", "NEUTRAL"))
    evidence = serializers.CharField(max_length=2000)
    source = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class DistinctivenessResultSerializer(serializers.Serializer):
    """Contrato `DistinctivenessResult` del frontend (tab Distintividad).

    Serializa el dataclass del motor O el dict persistido: DRF resuelve el
    `source` igual sobre atributos que sobre claves de dict.

    `reasoningSteps` / `criteria` / `modelVersion` son `required=False`:
    si el resultado persistido es anterior a la traza, los campos NO
    aparecen en la respuesta y el frontend oculta las secciones nuevas
    (compatibilidad hacia atrás sin migración de datos).
    """

    level = serializers.ChoiceField(choices=("HIGH", "MEDIUM", "LOW", "NONE"))
    isGeneric = serializers.BooleanField(source="is_generic")
    isDescriptive = serializers.BooleanField(source="is_descriptive")
    isLackingDistinctiveness = serializers.BooleanField(source="is_lacking")
    confidence = serializers.FloatField()
    explanation = serializers.CharField()
    normativeReference = serializers.CharField(source="normative_reference")
    suggestions = serializers.ListField(child=serializers.CharField(), required=False)
    reasoningSteps = ReasoningStepSerializer(source="reasoning_steps", many=True, required=False)
    criteria = DistinctivenessCriterionSerializer(many=True, required=False)
    modelVersion = serializers.CharField(source="model_version", required=False, allow_blank=True)
