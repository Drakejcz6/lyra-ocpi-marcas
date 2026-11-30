"""Servicios de exámenes: contexto del motor de IA, score y arranque del análisis."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.db import transaction

from apps.ai_engine.interfaces import SignContext
from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import business_conflict
from apps.common.jobs import create_job, update_job
from apps.common.locks import acquire_lock, release_lock
from apps.exams.models import Exam, ExamDocument, ExamDocumentType, ExamStatus

if TYPE_CHECKING:  # pragma: no cover
    from rest_framework.request import Request

    from apps.accounts.models import User

logger = logging.getLogger("ocpi.exams")

# TTL del candado lógico por examen (SETNX en Redis/LocMem): cubre el análisis
# completo y actúa como red de seguridad si el worker muere a mitad de camino.
ANALYSIS_LOCK_TTL_SECONDS = 600


def analysis_lock_ttl() -> int:
    """TTL del lock de análisis: único punto de verdad (rev 6, cierra H3).

    Nunca menor que el límite DURO de la tarea + 30 s de margen. Lo comparten:

    - ``start_analysis`` (adquiere y transfiere el token a run_analysis): si
      adquiriera con ``ANALYSIS_LOCK_TTL_SECONDS`` a secas, el lock expiraría
      a los 600 s de un análisis de hasta 1020 s — exactamente la ventana que
      ``_ANALYSIS_LOCK_TTL`` de la tarea cerraba solo para su rama sin token.
    - ``run_analysis`` (``apps/exams/tasks.py`` rev 6:
      ``_ANALYSIS_LOCK_TTL = analysis_lock_ttl()``).
    - ``revert_stale_analyses`` (sweeper de beat): corte = ttl + 60 s, que
      por construcción queda SIEMPRE por encima del límite duro.

    Si se sube CELERY_TASK_TIME_LIMIT, TTL y corte suben solos.
    """
    return max(
        ANALYSIS_LOCK_TTL_SECONDS,
        int(getattr(settings, "CELERY_TASK_TIME_LIMIT", 0) or 0) + 30,
    )


# =============================================================================
# Helpers privados para build_engine_context
# =============================================================================


def _safe_file_path(field_file: Any) -> str | None:
    """Devuelve el path local del FileField, o None si no aplica.

    ``FileField.path`` falla con ``ValueError`` si el campo está vacío y con
    ``NotImplementedError`` en storages remotos (S3, GCS, Azure Blob...). En
    ambos casos el motor degrada (no puede hacer OCR/embedding de esa fuente),
    pero el pipeline NO debe romperse: se devuelve ``None`` y el motor reporta
    el issue correspondiente (``PowerIssue`` ERROR o simplemente omite la
    comparación visual).
    """
    if not field_file:
        return None
    try:
        return field_file.path
    except (ValueError, NotImplementedError, AttributeError):
        return None


def _latest_power_document_path(exam: Exam) -> str | None:
    """Path del poder notarial más reciente del examen, o None.

    Query específica (no usa ``prefetch_related``) para limitar a 1 fila:
    el motor solo necesita el poder vigente, no el histórico completo. El
    ``.only("file")`` evita traer columnas que no se usan.
    """
    doc = (
        ExamDocument.objects.filter(exam=exam, doc_type=ExamDocumentType.POWER)
        .order_by("-created_at")
        .only("file")
        .first()
    )
    if doc is None:
        return None
    return _safe_file_path(doc.file)


# =============================================================================
# Contexto del motor de IA
# =============================================================================


def build_engine_context(
    exam: Exam,
    *,
    reference_trademarks: tuple[Any, ...] = (),
    glossary: tuple[Any, ...] = (),
) -> SignContext:
    """Construye el DTO ``SignContext`` que consume el motor de IA.

    Privacidad: la PII del solicitante (``tax_id``, domicilio, teléfono) NO
    viaja al motor; solo el nombre y el país (decisión de minimización de
    datos, ver ``docs/REAL_AI_ENGINE.md``).

    Contrato de los catálogos (ver ``interfaces.SignContext``):

    - ``reference_trademarks``: marcas existentes contra las que comparar.
      Cada elemento debe exponer al menos ``name`` (o ``trademark_name``) y
      ``niza_class``. Opcionales: ``description``, ``holder``, ``image_path``,
      ``registration_number``, ``source``. Sirven dataclasses, dicts u
      objetos ORM (el motor los lee con ``_field`` = getattr / dict.get).

      **TODO**: este builder NO carga las marcas de referencia por sí solo
      porque su fuente no es el ORM del examen: suele ser un registro externo,
      una API o un dataset pre-cargado (p. ej. ``apps.interference``). El
      llamador debe pasarlas **pre-cargadas y cacheadas** para no repetir la
      consulta en cada examen del batch. Si se dejan vacías, el motor
      devuelve ``InterferenceResult(items=[])`` honestamente (no inventa).

    - ``glossary``: términos del glosario Niza con su clase. Cada elemento
      debe exponer ``term`` y ``niza_class``. Mismo razonamiento: el llamador
      lo carga una vez y lo reutiliza. Si se deja vacío, ``validate_niza``
      devuelve items sin sugerencia (``confidence=0``, ``is_valid=True``).

    Ejemplo de carga en el worker (una vez por proceso o por batch, NUNCA por
    examen — el glosario y las referencias son catálogos estáticos):

        from apps.glossary.models import GlossaryTerm  # ajustar al modelo real
        glossary = tuple(GlossaryTerm.objects.values("term", "niza_class"))

        from apps.interference.models import ReferenceTrademark  # si existe
        refs = tuple(
            ReferenceTrademark.objects.values(
                "name", "niza_class", "description", "holder",
                "image_path", "registration_number", "source",
            )
        )

        ctx = build_engine_context(exam, reference_trademarks=refs, glossary=glossary)

    Eficiencia: el ``exam`` debe venir con ``prefetch_related("products")``
    (lo hace ``run_analysis`` en ``tasks.py``); si no, ``exam.products.all()``
    dispara una query extra. El poder se consulta aparte con
    ``_latest_power_document_path`` (1 query con LIMIT 1).
    """
    products = tuple((product.term, product.niza_class) for product in exam.products.all())
    representative = exam.representative

    return SignContext(
        # --- Datos sustantivos del expediente (todos los motores) ---
        exam_id=str(exam.pk),
        file_number=exam.file_number,
        trademark_name=exam.trademark_name,
        sign_type=str(exam.sign_type),
        sign_description=exam.sign_description,
        niza_class=exam.niza_class,
        products=products,
        applicant_name=exam.applicant.name,
        applicant_country=exam.applicant.country,
        filed_at=exam.filed_at,
        has_representative=representative is not None,
        representative_name=representative.name if representative else "",
        power_number=representative.power_number if representative else "",
        power_date=representative.power_date if representative else None,
        # --- Opcionales para motores avanzados (RealAIEngine) ---
        sign_image_path=_safe_file_path(exam.sign_image),
        power_document_path=_latest_power_document_path(exam),
        reference_trademarks=reference_trademarks,
        glossary=glossary,
    )


# =============================================================================
# Score consolidado
# =============================================================================


def compute_ai_confidence(
    niza_overall: float,
    distinct_confidence: float,
    power_score: float,
    max_interference: float,
) -> float:
    """Confianza global ponderada del análisis, en escala 0.0–1.0.

    IMPORTANTE — contrato de escala:
      Todos los argumentos y el retorno están en **0.0–1.0**. Coincide con
      ``Exam.ai_confidence`` (``CheckConstraint 0 ≤ x ≤ 1``) y con lo que
      espera el frontend (multiplica por 100 para mostrar porcentaje).

      Los callers que obtengan valores en 0–100 (p. ej. ``Interference.score``
      o ``NizaValidationResult.overall_confidence`` si el motor los devuelve
      así) deben dividirlos entre 100 ANTES de llamar aquí.

    Pesos: Niza 35%, distintividad 30%, poder 20% y ausencia de
    interferencias 15% (``1 - max_interference``).
    """
    weighted = (
        0.35 * niza_overall
        + 0.30 * distinct_confidence
        + 0.20 * power_score
        + 0.15 * (1.0 - max_interference)
    )
    return round(max(0.0, min(1.0, weighted)), 4)


# =============================================================================
# Arranque del análisis
# =============================================================================


def start_analysis(exam: Exam, user: "User", request: "Request") -> str:
    """Encola el análisis de IA del examen y devuelve el ``job_id``.

    Reglas de concurrencia (hallazgo "análisis duplicado"):

    - Candado lógico SETNX ``analysis:{exam_id}`` (TTL 600 s): dos POST
      simultáneos producen un 200 y un 409 ``ANALYSIS_IN_PROGRESS``. El dueño
      del candado es la tarea Celery, que lo libera al terminar (o el TTL si
      el worker muere).
    - Transacción atómica con ``select_for_update`` y re-chequeo del estado
      bajo lock (TOCTOU) como segunda línea de defensa en PostgreSQL.
    """
    lock_name = f"analysis:{exam.pk}"
    lock_token = acquire_lock(lock_name, analysis_lock_ttl())
    if lock_token is None:
        raise business_conflict("El análisis ya está en proceso.", "ANALYSIS_IN_PROGRESS")

    try:
        with transaction.atomic():
            locked_exam = Exam.objects.select_for_update().get(pk=exam.pk)
            if locked_exam.status == ExamStatus.IN_ANALYSIS:
                raise business_conflict("El análisis ya está en proceso.", "ANALYSIS_IN_PROGRESS")

            job_id = create_job("Análisis de IA")
            update_job(job_id, status="RUNNING", progress=0, stage="Iniciando")
            locked_exam.status = ExamStatus.IN_ANALYSIS
            locked_exam.add_status_event(ExamStatus.IN_ANALYSIS, actor=user.username)
            locked_exam.save(update_fields=["status", "updated_at"])
            record_audit_event(
                action=AuditAction.ANALYSIS_STARTED,
                resource_type="exam",
                resource_id=str(locked_exam.pk),
                actor=user,
                target=locked_exam.file_number,
                payload={"jobId": job_id},
                request=request,
            )
    except Exception:
        release_lock(lock_name, lock_token)
        raise

    # Importación diferida: tasks.py importa services y evita el ciclo.
    # El token viaja en los argumentos: la tarea dueña libera el candado.
    from apps.exams import tasks

    tasks.run_analysis.delay(str(exam.pk), job_id, lock_token)
    return job_id
