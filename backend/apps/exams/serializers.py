"""Serializadores de exámenes: formas exactas del contrato TS (ExamSummary/ExamDetail)."""

from rest_framework import serializers

from apps.exams.models import Applicant, Exam, ExamProduct, ExamStatusEvent, Representative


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
    trademarkName = serializers.CharField(source="trademark_name")
    signType = serializers.CharField(source="sign_type")
    applicantName = serializers.SerializerMethodField(method_name="get_applicant_name")
    nizaClass = serializers.IntegerField(source="niza_class")
    aiConfidence = serializers.FloatField(source="ai_confidence", allow_null=True)
    filedAt = serializers.DateField(source="filed_at")
    updatedAt = serializers.DateTimeField(source="updated_at")
    assignedTo = serializers.SerializerMethodField(method_name="get_assigned_to")

    class Meta:
        model = Exam
        # Anotado como tuple[str, ...] (y no la tupla literal): permite que las
        # subclases (ExamDetailSerializer.Meta) concatenen campos adicionales
        # sin chocar con la invarianza de tuplas fijas de mypy.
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
