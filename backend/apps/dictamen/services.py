"""Servicios del dictamen: reconstrucción del bundle, generación, edición y PDF."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from apps.ai_engine.interfaces import (
    AnalysisBundle,
    InterferenceItem,
    InterferenceResult,
    NizaItemResult,
    NizaValidationResult,
    OcrBoundingBox,
    PowerFields,
    PowerIssue,
    PowerValidationResult,
)
from apps.ai_engine.interfaces import (
    DistinctivenessResult as DistinctivenessEvaluation,
)
from apps.ai_engine.registry import get_ai_engine
from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import ApiError, business_conflict
from apps.dictamen.models import (
    DraftDictamen,
    DraftDictamenRevision,
    GeneratedBy,
    Recommendation,
    RevisionOrigin,
)
from apps.distinctiveness.models import DistinctivenessResult as DistinctivenessRecord
from apps.documents.models import PowerValidation
from apps.exams.models import ExamStatus
from apps.interference.models import Interference
from apps.niza.models import NizaValidation

if TYPE_CHECKING:
    from apps.accounts.models import User
    from apps.exams.models import Exam

ANALYSIS_INCOMPLETE_MESSAGE = (
    "El análisis de IA no está completo. Ejecute el análisis antes de generar el dictamen."
)

# Estados que CONGELAN el dictamen (hallazgo P2.11): tras una decisión
# terminal el borrador es evidencia legal y no admite más ediciones. Mapeo
# del hallazgo (APROBADA, DENEGADA, ARCHIVADA) a este dominio: APPROVED y
# REJECTED son los estados terminales producidos por decisiones ACCEPT/
# REJECT; ARCHIVADA no existe en ExamStatus (equivalente operativo: una
# versión ARCHIVED del modelo no afecta al examen). Los estados no
# terminales con análisis (IN_ANALYSIS, AI_COMPLETED, IN_REVIEW, OBSERVED)
# permanecen editables para no romper el flujo del frontend
# (análisis -> borrador -> edición -> decisión).
DRAFT_LOCKED_STATUSES: frozenset[str] = frozenset({ExamStatus.APPROVED, ExamStatus.REJECTED})
DRAFT_LOCKED_MESSAGE = (
    "El dictamen está congelado: el examen tiene una decisión final registrada "
    "y el borrador no admite más ediciones (integridad del dictamen emitido)."
)


def _assert_draft_unlocked(exam: Exam, draft: DraftDictamen | None = None) -> None:
    """Guardia de ciclo de vida (hallazgo P2.11): 409 DRAFT_LOCKED.

    Congela la edición/regeneración cuando el examen está en estado terminal
    (APPROVED/REJECTED por una decisión ACCEPT/REJECT) o cuando el borrador
    ya fue marcado congelado (`is_frozen=True`, seteado en la MISMA
    transacción que la decisión, servicio `freeze_draft_for_decision`).
    """
    if exam.status in DRAFT_LOCKED_STATUSES or (draft is not None and draft.is_frozen):
        raise business_conflict(DRAFT_LOCKED_MESSAGE, "DRAFT_LOCKED")


def _snapshot_revision(draft: DraftDictamen) -> DraftDictamenRevision:
    """Archiva el contenido ACTUAL del borrador como revisión inmutable.

    Idempotente vía UNIQUE (exam, version): archivar dos veces la misma
    versión es una operación nula (get_or_create), lo que permite llamarlo
    tanto al generar (v IA) como antes/después de cada PATCH (v humanas) sin
    duplicar historial. Los borradores PREVIOS a esta función quedan
    backfilled en su primer PATCH (la versión antigua se archiva antes de
    aplicarse los cambios).
    """
    origin = (
        RevisionOrigin.HUMANO if draft.generated_by == GeneratedBy.HUMANO else RevisionOrigin.IA
    )
    revision, _ = DraftDictamenRevision.objects.get_or_create(
        exam=draft.exam,
        version=draft.version,
        defaults={
            "conclusion": draft.conclusion,
            "legal_basis": list(draft.legal_basis or []),
            "analysis": draft.analysis or "",
            "recommendation": draft.recommendation,
            "confidence": draft.confidence,
            "origin": origin,
            "edited_by": draft.edited_by,
        },
    )
    return revision


def freeze_draft_for_decision(exam: Exam) -> bool:
    """Congela el borrador tras una decisión terminal (hallazgo P2.11).

    Llamado por `apps.decisions.services._persist_decision` DENTRO de la
    transacción de la decisión: la congelación es atómica con la transición
    de estado del examen (nunca hay una ventana con decisión registrada y
    borrador editable). Devuelve True si existía borrador y quedó congelado.
    """
    updated = DraftDictamen.objects.filter(exam=exam).update(is_frozen=True)
    return updated > 0


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de reconstrucción del bundle
# ─────────────────────────────────────────────────────────────────────────────


def _raw_field(obj: Any, key: str, default: Any = None) -> Any:
    """Acceso defensivo: funciona con dicts (JSONField) y con modelos.

    `build_bundle` reconstruye el bundle desde registros persistidos. Algunos
    campos (`power.issues`, `power.bounding_boxes`) son JSONField (lista de
    dicts) en el modelo actual; otros (`niza.items`) son reverse FK
    (RelatedManager). Este helper abstrae la diferencia: si `obj` es dict,
    usa `.get()`; si es modelo, usa `getattr()`.
    """
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _as_iterable(value: Any) -> list[Any]:
    """Normaliza a lista a partir de un Manager, un JSONField o None.

    - RelatedManager (reverse FK) → list(value.all())
    - JSONField con lista/tupla   → list(value)
    - None o cualquier otro       → []

    Evita el `TypeError: 'RelatedManager' object is not iterable` que ocurría
    con `for raw in (record.items or [])` cuando `items` es reverse FK.
    """
    if value is None:
        return []
    if hasattr(value, "all") and callable(value.all):
        return list(value.all())
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def build_bundle(exam: Exam) -> AnalysisBundle:
    """Reconstruye el `AnalysisBundle` desde los datos persistidos del análisis.

    Los marcadores de análisis completo son los registros OneToOne
    (NizaValidation, DistinctivenessResult, PowerValidation); si falta alguno
    se lanza un conflicto de negocio. Las interferencias se reconstruyen como
    lista (posiblemente vacía: el contrato de UI admite el estado vacío).
    """
    niza_record = (
        NizaValidation.objects.filter(exam=exam)
        .prefetch_related("items")  # evita N+1 al iterar .items.all()
        .first()
    )
    distinctiveness_record = DistinctivenessRecord.objects.filter(exam=exam).first()
    power_record = PowerValidation.objects.filter(exam=exam).first()
    if niza_record is None or distinctiveness_record is None or power_record is None:
        raise business_conflict(ANALYSIS_INCOMPLETE_MESSAGE, "ANALYSIS_INCOMPLETE")

    interferences = [
        InterferenceItem(
            trademark_name=interference.trademark_name,
            holder=interference.holder or "",
            niza_class=interference.niza_class,
            similarity_types=list(interference.similarity_types or []),
            score=interference.score,
            explanation=interference.explanation or "",
            source=interference.source,
            registration_number=interference.registration_number or None,
            visual_similarity_url=interference.visual_similarity_url or None,
        )
        for interference in Interference.objects.filter(exam=exam).order_by("-score")
    ]

    # `niza_record.items` es un RelatedManager (reverse FK de
    # NizaValidationItem), NO un JSONField. `.all()` devuelve un QuerySet de
    # modelos, por eso se accede con atributos (`.term`, `.current_class`,
    # ...) en lugar de con `.get()`. `current_class`/`suggested_class` pueden
    # ser None (null=True en el modelo) → fallback a 0.
    niza_items = [
        NizaItemResult(
            term=raw.term or "",
            current_class=raw.current_class or 0,
            suggested_class=raw.suggested_class or 0,
            confidence=raw.confidence or 0.0,
            is_valid=raw.is_valid,
            observation=raw.observation or "",
        )
        for raw in niza_record.items.all()
    ]

    distinctiveness = DistinctivenessEvaluation(
        level=distinctiveness_record.level,
        is_generic=distinctiveness_record.is_generic,
        is_descriptive=distinctiveness_record.is_descriptive,
        is_lacking=distinctiveness_record.is_lacking,
        confidence=distinctiveness_record.confidence,
        explanation=distinctiveness_record.explanation or "",
        normative_reference=distinctiveness_record.normative_reference or "",
        suggestions=list(distinctiveness_record.suggestions or []),
    )

    fields_raw = power_record.fields or {}
    power = PowerValidationResult(
        document_name=power_record.document_name or "",
        document_url="",  # no se persiste; el serializador lo computa
        ocr_text=power_record.ocr_text or "",
        fields=PowerFields(
            holder_name=str(fields_raw.get("holder_name", "") or ""),
            representative_name=str(fields_raw.get("representative_name", "") or ""),
            power_number=str(fields_raw.get("power_number", "") or ""),
            power_date=fields_raw.get("power_date"),
            valid_until=fields_raw.get("valid_until"),
        ),
        # `issues` y `bounding_boxes`: si son JSONField (lista de dicts),
        # `_as_iterable` los devuelve tal cual y `_raw_field` accede con
        # `.get()`. Si en el futuro se modelan como reverse FK, `_as_iterable`
        # los materializa con `.all()` y `_raw_field` con `getattr()`. El
        # contrato del bundle queda intacto en ambos casos.
        issues=[
            PowerIssue(
                field=str(_raw_field(raw, "field", "") or ""),
                message=str(_raw_field(raw, "message", "") or ""),
                severity=str(_raw_field(raw, "severity", "WARNING") or "WARNING"),
            )
            for raw in _as_iterable(power_record.issues)
        ],
        bounding_boxes=[
            OcrBoundingBox(
                field=str(_raw_field(raw, "field", "") or ""),
                label=str(_raw_field(raw, "label", "") or ""),
                x=float(_raw_field(raw, "x", 0) or 0),
                y=float(_raw_field(raw, "y", 0) or 0),
                width=float(_raw_field(raw, "width", 0) or 0),
                height=float(_raw_field(raw, "height", 0) or 0),
                confidence=float(_raw_field(raw, "confidence", 0) or 0),
            )
            for raw in _as_iterable(power_record.bounding_boxes)
        ],
        ocr_confidence=power_record.ocr_confidence or 0.0,
    )

    return AnalysisBundle(
        interferences=InterferenceResult(items=interferences),
        niza=NizaValidationResult(
            items=niza_items,
            overall_confidence=niza_record.overall_confidence or 0.0,
            summary=niza_record.summary or "",
        ),
        distinctiveness=distinctiveness,
        power=power,
    )


@transaction.atomic
def generate_draft(exam: Exam, user: User | None, request: Any = None) -> DraftDictamen:
    """Genera (o regenera) el borrador del dictamen con el motor de IA.

    Regenerar incrementa la versión y restablece la autoría a IA; registra
    el evento de auditoría DRAFT_GENERATED. Guardia de ciclo de vida (P2.11):
    si el examen está decidido (APPROVED/REJECTED) o el borrador congelado,
    NO se regenera (409 DRAFT_LOCKED). Cada versión generada queda archivada
    en DraftDictamenRevision.
    """
    from apps.exams.services import build_engine_context  # import diferido (app exams)

    previous = DraftDictamen.objects.filter(exam=exam).first()
    _assert_draft_unlocked(exam, previous)

    ctx = build_engine_context(exam)
    bundle = build_bundle(exam)
    result = get_ai_engine().draft_dictamen(ctx, bundle)

    version = previous.version + 1 if previous else 1
    instance, _ = DraftDictamen.objects.update_or_create(
        exam=exam,
        defaults={
            "conclusion": result.conclusion,
            "legal_basis": list(result.legal_basis or []),
            "analysis": result.analysis or "",
            "recommendation": result.recommendation or Recommendation.OBSERVE,
            "confidence": result.confidence,
            "version": version,
            "generated_by": GeneratedBy.IA,
            "edited_at": None,
            "edited_by": None,
            "is_frozen": False,
        },
    )
    _snapshot_revision(instance)
    record_audit_event(
        action=AuditAction.DRAFT_GENERATED,
        resource_type="exam",
        resource_id=str(exam.pk),
        actor=user,
        target=exam.file_number,
        payload={"version": version, "recommendation": result.recommendation},
        request=request,
    )
    return instance


_MISSING = object()


def _get_payload_value(payload: dict, *keys: str) -> Any:
    """Devuelve el primer valor presente en `payload` (acepta snake y camelCase)."""
    for key in keys:
        if key in payload:
            return payload[key]
    return _MISSING


@transaction.atomic
def update_draft(
    exam: Exam, payload: dict, user: User | None, request: Any = None
) -> DraftDictamen:
    """Aplica la edición humana del borrador con reglas de ciclo de vida (P2.11).

    Reglas: (1) el examen debe estar en estado editable (no APPROVED/
    REJECTED, ver `DRAFT_LOCKED_STATUSES`) y el borrador no congelado, si no
    409 DRAFT_LOCKED; (2) CADA PATCH crea una NUEVA versión (version += 1) y
    archiva el contenido anterior en `DraftDictamenRevision` (historial
    completo, incluida la versión que nace de este PATCH); (3) la edición se
    audita (DRAFT_EDITED) en la misma transacción. Acepta claves snake_case
    o camelCase (legal_basis | legalBasis) porque el parser camelCase y/o el
    serializador pueden entregar cualquiera de las dos.
    """
    try:
        instance = DraftDictamen.objects.select_for_update().get(exam=exam)
    except DraftDictamen.DoesNotExist:
        raise ApiError(
            "NOT_FOUND", "No existe borrador. Genere el dictamen primero.", 404
        ) from None

    _assert_draft_unlocked(exam, instance)

    # Historial: la versión VIGENTE hasta ahora se archiva antes de mutarla
    # (idempotente: si ya está archivada no se duplica).
    _snapshot_revision(instance)

    conclusion = _get_payload_value(payload, "conclusion")
    if conclusion is not _MISSING:
        instance.conclusion = conclusion
    legal_basis = _get_payload_value(payload, "legal_basis", "legalBasis")
    if legal_basis is not _MISSING:
        instance.legal_basis = list(legal_basis or [])
    analysis = _get_payload_value(payload, "analysis")
    if analysis is not _MISSING:
        instance.analysis = analysis
    recommendation = _get_payload_value(payload, "recommendation")
    if recommendation is not _MISSING:
        instance.recommendation = recommendation

    instance.version += 1  # cada PATCH crea una nueva versión (P2.11)
    instance.generated_by = GeneratedBy.HUMANO
    instance.edited_at = timezone.now()
    instance.edited_by = user
    instance.save()

    # La nueva versión también queda archivada: el historial contiene el
    # contenido EXACTO de todas las versiones que existieron.
    _snapshot_revision(instance)

    record_audit_event(
        action=AuditAction.DRAFT_EDITED,
        resource_type="exam",
        resource_id=str(exam.pk),
        actor=user,
        target=exam.file_number,
        payload={"version": instance.version, "fields": list(payload.keys())},
        request=request,
    )
    return instance


def export_pdf(exam: Exam) -> tuple[bytes, str]:
    """Renderiza y genera el PDF del borrador; devuelve (bytes, nombre_archivo).

    Regla 10: no se permite exportar un dictamen aprobatorio si la
    documentación de poder presenta incidencias con severidad ERROR.
    """
    try:
        draft = DraftDictamen.objects.get(exam=exam)
    except DraftDictamen.DoesNotExist:
        raise ApiError("NOT_FOUND", "No existe borrador de dictamen.", 404) from None

    if draft.recommendation == Recommendation.APPROVE:
        power = PowerValidation.objects.filter(exam=exam).first()
        if power is not None and any(
            (issue or {}).get("severity") == "ERROR" for issue in (power.issues or [])
        ):
            raise business_conflict(
                "No se puede exportar el dictamen aprobatorio: "
                "la documentación de poder es inválida.",
                "POWER_INVALID",
            )

    try:
        from weasyprint import HTML  # import diferido: dependencia opcional del servidor
    except ImportError:
        raise ApiError(
            "SERVER", "El generador de PDF no está disponible en este servidor.", 501
        ) from None

    context = {
        "exam": exam,
        "draft": draft,
        "interferences": Interference.objects.filter(exam=exam).order_by("-score"),
        "niza": NizaValidation.objects.filter(exam=exam).first(),
        "distinctiveness": DistinctivenessRecord.objects.filter(exam=exam).first(),
        "power": PowerValidation.objects.filter(exam=exam).first(),
        "institution": "Oficina Cubana de la Propiedad Industrial (OCPI)",
        "generated": timezone.now(),
    }
    rendered = render_to_string("dictamen/dictamen.html", context)
    pdf_bytes: bytes = HTML(string=rendered, base_url=str(settings.BASE_DIR)).write_pdf()
    filename = f"dictamen-{exam.file_number}-v{draft.version}.pdf"

    # Persistencia opcional del PDF para consulta histórica en el admin.
    if not draft.pdf:
        draft.pdf.save(filename, ContentFile(pdf_bytes), save=False)
        draft.save(update_fields=["pdf"])

    return pdf_bytes, filename
