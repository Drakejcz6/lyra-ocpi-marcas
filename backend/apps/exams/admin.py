"""Admin de exams: expedientes, partes y resultados de lectura rápida."""

from django.contrib import admin

from apps.exams.models import Applicant, Exam, ExamProduct, ExamStatusEvent, Representative


class ExamProductInline(admin.TabularInline):
    """Productos/servicios editables desde el expediente."""

    model = ExamProduct
    extra = 0


class ExamStatusEventInline(admin.TabularInline):
    """Historial de estados (solo lectura)."""

    model = ExamStatusEvent
    extra = 0
    can_delete = False
    readonly_fields = ("status", "timestamp", "actor", "note")

    def has_add_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False


@admin.register(Applicant)
class ApplicantAdmin(admin.ModelAdmin):
    """Solicitantes (PII cifrada: no buscable desde el admin)."""

    list_display = ("name", "country", "created_at")
    search_fields = ("name",)
    list_filter = ("country",)


@admin.register(Representative)
class RepresentativeAdmin(admin.ModelAdmin):
    """Representantes y datos de poder."""

    list_display = ("name", "firm", "power_number", "power_date")
    search_fields = ("name", "firm", "power_number")


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    """Expedientes con indicadores clave y filtro por estado."""

    list_display = (
        "file_number",
        "trademark_name",
        "sign_type",
        "niza_class",
        "status",
        "ai_confidence",
        "requires_human_review",
        "applicant",
        "assigned_to",
        "filed_at",
    )
    list_filter = ("status", "sign_type", "niza_class", "requires_human_review")
    search_fields = ("file_number", "trademark_name", "applicant__name")
    list_select_related = ("applicant", "assigned_to")
    inlines = (ExamProductInline, ExamStatusEventInline)
