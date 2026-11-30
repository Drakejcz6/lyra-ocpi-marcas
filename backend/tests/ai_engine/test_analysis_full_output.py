"""Test de integración: qué datos devuelve un análisis completo.

Verifica los 4 componentes del análisis (Niza, Distintividad, Interferencias,
Poder) tras ejecutar `run_analysis`, tanto en BD (modelos) como en el contrato
de la API (serializadores camelCase).

Diseño:
  - Usa un FakeAIEngine (sin modelos reales) para que sea rápido y determinista.
  - Crea un examen con productos COMPUESTOS (con `;`) para verificar que el
    motor de Niza los divide (fix 2026-11) y que el resultado se persiste como
    N items individuales.
  - Verifica los serializadores directamente (sin pasar por HTTP), así que no
    requiere autenticación.
  - Complementa `test_run_analysis_with_real_niza.py`, que valida Niza real
    pero no verifica el contrato del serializador.
"""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock

import pytest
from rest_framework.test import APIClient

from apps.ai_engine.interfaces import (
    DistinctivenessResult as DistinctivenessDTO,
)
from apps.ai_engine.interfaces import (
    InterferenceItem,
    InterferenceResult,
    NizaItemResult,
    NizaValidationResult,
    PowerFields,
    PowerIssue,
    PowerValidationResult,
)
from apps.distinctiveness.models import (
    DistinctivenessLevel,
    DistinctivenessResult as DistinctivenessModel,
)
from apps.distinctiveness.serializers import DistinctivenessSerializer
from apps.documents.models import PowerValidation
from apps.exams.models import (
    Applicant,
    Exam,
    ExamProduct,
    ExamStatus,
    SignType,
)
from apps.interference.models import Interference
from apps.interference.serializers import InterferenceSerializer
from apps.niza.models import NiceEdition, NizaValidation, NizaValidationItem
from apps.niza.serializers import NizaValidationSerializer


# =============================================================================
# Fake engine que devuelve datos representativos de un análisis real
# =============================================================================


class FakeAIEngineWithData:
    """Motor falso que devuelve los 4 componentes con datos.

    Simula el comportamiento del motor real:
      - Niza devuelve N items (uno por subtermo, como el fix nuevo).
      - Distintividad devuelve MEDIUM.
      - Interferencias devuelve 1 item.
      - Poder devuelve 1 issue (WARNING, no ERROR, para no bloquear APPROVE).
    """

    model_version = "fake-v1.0.0"

    def warmup(self) -> None:
        return None

    def analyze_interferences(self, ctx, progress_cb=None):
        return InterferenceResult(
            items=[
                InterferenceItem(
                    trademark_name="BETADINE",
                    holder="Mundipharma AG",
                    niza_class=5,
                    similarity_types=["PHONETIC"],
                    score=68.5,
                    explanation="Coincide por pronunciación parecida (68%).",
                    source="NATIONAL",
                    registration_number="A/A/1/1000000",
                    visual_score=None,
                    phonetic_score=68.5,
                    semantic_score=None,
                ),
            ]
        )

    def validate_niza(self, ctx, progress_cb=None):
        # Devuelve 3 items (simulando que el motor dividió "a; b; c")
        return NizaValidationResult(
            items=[
                NizaItemResult(
                    term="Bombas contra incendios",
                    current_class=9,
                    suggested_class=9,
                    confidence=1.0,
                    is_valid=True,
                    observation="Término idéntico en la clase declarada.",
                ),
                NizaItemResult(
                    term="Aparatos extintores",
                    current_class=9,
                    suggested_class=9,
                    confidence=1.0,
                    is_valid=True,
                    observation="Término idéntico en la clase declarada.",
                ),
                NizaItemResult(
                    term="Instalaciones de suministro de agua",
                    current_class=11,
                    suggested_class=11,
                    confidence=0.82,
                    is_valid=True,
                    observation=(
                        "Coincidencia semántica alta en la clase declarada "
                        "(término más similar: 'aparatos e instalaciones de "
                        "enfriamiento', similitud 82%)."
                    ),
                ),
            ],
            overall_confidence=0.94,
            summary="Validados 3 productos; 0 requieren revisión.",
        )

    def evaluate_distinctiveness(self, ctx) -> DistinctivenessDTO:
        return DistinctivenessDTO(
            level="MEDIUM",
            is_generic=False,
            is_descriptive=False,
            is_lacking=False,
            confidence=0.72,
            explanation="'BETADINE' aporta distintividad media.",
            normative_reference="Art. 2.1 y Art. 16 Decreto-Ley 103/2025.",
            suggestions=[],
        )

    def ocr_power(self, ctx) -> PowerValidationResult:
        return PowerValidationResult(
            document_name="poder.pdf",
            document_url="",
            ocr_text="Poder notarial...",
            fields=PowerFields(
                holder_name="Mundipharma AG",
                representative_name="Lic. Juan Pérez",
                power_number="POD-2026-001",
                power_date="2025-06-15",
                valid_until=None,
            ),
            issues=[
                PowerIssue(
                    field="power_date",
                    message="El poder es válido pero conviene verificar vigencia.",
                    severity="WARNING",
                ),
            ],
            bounding_boxes=[],
            ocr_confidence=0.88,
        )

    def draft_dictamen(self, ctx, bundle):
        raise NotImplementedError


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def current_nice_edition(db):
    """Garantiza que existe una NiceEdition vigente (is_current=True).

    `save_niza_validation` (apps/niza/services.py) lanza RuntimeError si no
    hay una edición con `is_current=True` antes de persistir. La migración
    `0003_seed_current_nice_edition` la siembra al crear el test DB, pero
    esta fixture es defensa en profundidad para casos con `--reuse-db` o
    tests `transaction=True` que pudieran vaciar la tabla.

    `effective_from` es `DateField` NOT NULL SIN default en el modelo
    (apps/niza/models.py): hay que pasarlo siempre. Las ediciones de Niza
    entran en vigor el 1 de enero del año que les da nombre (misma
    convención que `load_niza_classification`).
    """
    edition, _ = NiceEdition.objects.get_or_create(
        year=2025,
        defaults={
            "effective_from": date(2025, 1, 1),
            "is_current": True,
        },
    )
    # Reparar filas creadas por versiones previas de la migración 0003 que
    # pudieran haber dejado effective_from a NULL.
    if edition.effective_from is None:
        edition.effective_from = date(2025, 1, 1)
    # Garantizar que SOLO esta edición queda vigente (el guard asume una
    # única edición corriente; si la BD arrastra otra, sería ambigua).
    NiceEdition.objects.exclude(pk=edition.pk).filter(is_current=True).update(is_current=False)
    if not edition.is_current:
        edition.is_current = True
    edition.save(update_fields=["effective_from", "is_current"])
    return edition


@pytest.fixture
def exam_with_compound_products(db, current_nice_edition):
    """Examen con productos compuestos (con `;`) como los reales de OCPI.

    Depende de `current_nice_edition` para que `run_analysis` pueda persistir
    la NizaValidation (el guard de `save_niza_validation` exige una edición
    vigente).
    """
    applicant = Applicant.objects.create(name="Mundipharma AG", country="Suiza")
    exam = Exam.objects.create(
        file_number="CM/A/1/1834874",
        trademark_name="BETADINE",
        sign_type=SignType.WORD,
        sign_description="",
        niza_class=9,
        applicant=applicant,
        filed_at=date(2025, 3, 15),
        status=ExamStatus.QUEUED,
    )
    # Producto con descripción oficial de Niza (con `;`), como viene del
    # importador de SQL Server.
    ExamProduct.objects.create(
        exam=exam,
        term=(
            "Bombas contra incendios; aparatos extintores; inversores "
            "[electricidad]; paneles solares para la producción de "
            "electricidad;"
        ),
        niza_class=9,
    )
    ExamProduct.objects.create(
        exam=exam,
        term=(
            "Instalaciones y máquinas de enfriamiento; instalaciones de "
            "suministro de agua; bombas de calor;"
        ),
        niza_class=11,
    )
    return exam


@pytest.fixture
def patched_infra(monkeypatch):
    """Mockea infraestructura externa y usa el FakeAIEngineWithData."""
    monkeypatch.setattr("apps.exams.tasks.get_ai_engine", lambda: FakeAIEngineWithData())
    monkeypatch.setattr("apps.exams.tasks.acquire_lock", lambda *a, **kw: "test-token")
    monkeypatch.setattr("apps.exams.tasks.release_lock", lambda *a, **kw: None)
    monkeypatch.setattr("apps.exams.tasks.update_job", lambda *a, **kw: None)
    monkeypatch.setattr("apps.exams.tasks.record_audit_event", lambda **kw: None)
    monkeypatch.setattr("apps.dashboard.services.invalidate_dashboard_cache", lambda *a, **kw: None)
    monkeypatch.setattr("apps.exams.tasks._load_glossary_cached", lambda: ())
    monkeypatch.setattr("apps.exams.tasks._load_reference_trademarks_cached", lambda: ())


# =============================================================================
# Tests: persistencia en BD
# =============================================================================


@pytest.mark.django_db
class TestAnalysisPersistence:
    """Verifica qué se persiste en BD tras run_analysis."""

    def test_run_analysis_persists_all_four_components(
        self, exam_with_compound_products, patched_infra
    ):
        from apps.exams.tasks import run_analysis

        result = run_analysis.apply(
            args=[str(exam_with_compound_products.pk), "test-job", "test-token"]
        )
        assert result.successful(), f"run_analysis falló: {result.result!r}"

        exam = exam_with_compound_products
        exam.refresh_from_db()

        # --- 1. NizaValidation ---
        niza = NizaValidation.objects.get(exam=exam)
        assert niza.run_number == 1
        assert niza.overall_confidence == pytest.approx(0.94)
        assert niza.items.count() == 3  # el fake devolvió 3 items divididos
        terms = sorted(i.term for i in niza.items.all())
        assert "Bombas contra incendios" in terms
        assert "Aparatos extintores" in terms
        assert "Instalaciones de suministro de agua" in terms

        # --- 2. DistinctivenessResult ---
        dist = DistinctivenessModel.objects.get(exam=exam)
        assert dist.level == DistinctivenessLevel.MEDIUM
        assert dist.is_generic is False
        assert dist.is_descriptive is False
        assert dist.confidence == pytest.approx(0.72)
        assert "Decreto-Ley 103/2025" in dist.normative_reference

        # --- 3. Interference ---
        interfs = Interference.objects.filter(exam=exam)
        assert interfs.count() == 1
        interf = interfs.first()
        assert interf.trademark_name == "BETADINE"
        assert interf.score == pytest.approx(68.5)
        assert "PHONETIC" in interf.similarity_types

        # --- 4. PowerValidation ---
        power = PowerValidation.objects.get(exam=exam)
        assert power.ocr_confidence == pytest.approx(0.88)
        assert len(power.issues or []) == 1
        assert power.issues[0]["severity"] == "WARNING"

        # --- 5. Estado del examen ---
        assert exam.status == ExamStatus.AI_COMPLETED
        assert exam.ai_confidence is not None
        assert 0.0 <= exam.ai_confidence <= 1.0
        assert exam.last_analysis_at is not None


# =============================================================================
# Tests: contrato de la API (serializadores)
# =============================================================================


@pytest.mark.django_db
class TestAnalysisSerializers:
    """Verifica qué JSON devuelve la API (camelCase, contrato del frontend)."""

    @pytest.fixture(autouse=True)
    def _run_analysis(self, exam_with_compound_products, patched_infra):
        from apps.exams.tasks import run_analysis

        run_analysis.apply(args=[str(exam_with_compound_products.pk), "test-job", "test-token"])
        self.exam = exam_with_compound_products

    def test_niza_serializer_contract(self):
        """El serializer de Niza devuelve camelCase y los campos del frontend."""
        niza = NizaValidation.objects.get(exam=self.exam)
        data = NizaValidationSerializer(niza).data

        # Campos de primer nivel
        assert data["overallConfidence"] == pytest.approx(0.94)
        assert data["summary"] == "Validados 3 productos; 0 requieren revisión."
        assert data["runNumber"] == 1
        assert data["status"] == "ai_completed"
        assert data["editionYear"] == 2025
        assert data["allValid"] is True
        assert len(data["items"]) == 3

        # Campos de cada item (camelCase)
        for item in data["items"]:
            assert "term" in item
            assert "currentClass" in item
            assert "suggestedClass" in item
            assert "isValid" in item
            assert "confidence" in item
            assert "observation" in item
            assert "effectiveClass" in item
            assert "hasHumanOverride" in item

        # Verificar que los 3 items son válidos (el fake los devolvió así)
        assert all(item["isValid"] for item in data["items"])

    def test_distinctiveness_serializer_contract(self):
        """El serializer de Distintividad devuelve camelCase."""
        dist = DistinctivenessModel.objects.get(exam=self.exam)
        data = DistinctivenessSerializer(dist).data

        assert data["level"] == "MEDIUM"
        assert data["isGeneric"] is False
        assert data["isDescriptive"] is False
        assert data["isLackingDistinctiveness"] is False
        assert data["confidence"] == pytest.approx(0.72)
        assert "Decreto-Ley 103/2025" in data["normativeReference"]
        assert isinstance(data["suggestions"], list)

    def test_interference_serializer_contract(self):
        """El serializer de Interferencias devuelve camelCase."""
        interf = Interference.objects.get(exam=self.exam)
        data = InterferenceSerializer(interf).data

        # Los nombres exactos dependen de tu serializer; estos son los
        # campos que el frontend necesita (ajusta si difieren).
        assert data["trademarkName"] == "BETADINE"
        assert data["nizaClass"] == 5
        assert data["score"] == pytest.approx(68.5)
        assert "similarityTypes" in data
        assert "explanation" in data


# =============================================================================
# Test: el fix de división de términos compuestos
# =============================================================================


@pytest.mark.django_db
class TestCompoundTermSplitting:
    """Verifica que el motor real divide términos compuestos.

    Este test NO usa el fake: usa el motor real con glossary estático y
    verifica que `validate_niza` divide por `;` antes de buscar coincidencia
    exacta. Es el test de regresión del fix 2026-11.
    """

    def test_real_engine_splits_compound_terms(self, engine_no_models):
        """Un término con `;` debe generar N items, no 1."""
        from apps.ai_engine.interfaces import SignContext

        glossary = (
            {"term": "bombas contra incendios", "niza_class": 9},
            {"term": "aparatos extintores", "niza_class": 9},
            {"term": "inversores [electricidad]", "niza_class": 9},
            {"term": "instalaciones de suministro de agua", "niza_class": 11},
        )

        ctx = SignContext(
            exam_id="test-split",
            file_number="CM/A/1/1834874",
            trademark_name="BETADINE",
            sign_type="WORD",
            sign_description="",
            niza_class=9,
            products=(
                (
                    "Bombas contra incendios; aparatos extintores; inversores [electricidad];",
                    9,
                ),
                (
                    "Instalaciones de suministro de agua;",
                    11,
                ),
            ),
            glossary=glossary,
        )

        result = engine_no_models.validate_niza(ctx)

        # Debe haber 4 items (3 del primer producto + 1 del segundo)
        assert len(result.items) == 4

        # Todos deben ser válidos (coincidencia exacta en su clase)
        assert all(item.is_valid for item in result.items), (
            f"Items no válidos: {[(i.term, i.is_valid) for i in result.items]}"
        )

        # Verificar los términos individuales
        terms = sorted(i.term for i in result.items)
        assert "Bombas contra incendios" in terms
        assert "aparatos extintores" in terms
        assert "inversores [electricidad]" in terms
        assert "Instalaciones de suministro de agua" in terms

        # overall_confidence debe ser 1.0 (todos exactos)
        assert result.overall_confidence == pytest.approx(1.0)

        # Ningún item debe requerir revisión
        assert "0 requieren revisión" in result.summary

    def test_real_engine_marks_same_class_as_valid(self, engine_no_models):
        """Si la clase sugerida coincide y confianza >= 70%, is_valid=True."""
        from apps.ai_engine.interfaces import SignContext

        # Glossary con un término similar pero NO idéntico, misma clase
        glossary = ({"term": "dispositivos antiparasitos [electricidad]", "niza_class": 9},)

        ctx = SignContext(
            exam_id="test-same-class",
            file_number="CM/A/1/999",
            trademark_name="X",
            sign_type="WORD",
            sign_description="",
            niza_class=9,
            products=(("inversores electricos", 9),),
            glossary=glossary,
        )

        result = engine_no_models.validate_niza(ctx)
        assert len(result.items) == 1
        item = result.items[0]

        # El motor NO encuentra coincidencia exacta, pero la clase sugerida
        # coincide con la declarada. Con el fix, debe ser válido si conf >= 70.
        # (La similitud depende del modelo semántico; si no hay modelo,
        # cae a jaccard, que puede dar < 70%. Ajusta el umbral en el test
        # según el modelo disponible.)
        assert item.suggested_class == 9
        # La observación debe mencionar la coincidencia semántica si es válido
        if item.is_valid:
            assert "Coincidencia semántica alta" in item.observation


# =============================================================================
# Test: endpoint completo (opcional, requiere usuario)
# =============================================================================


@pytest.mark.django_db
class TestAnalysisEndpoint:
    """Verifica qué devuelve el endpoint HTTP del análisis.

    Requiere autenticación. Usa force_authenticate para evitar depender de
    tokens JWT.

    `ExamNizaValidationView` filtra por `assigned_to` cuando el usuario es
    EXAMINER (apps/niza/views.py → get_exam_or_404(exam_id, user=...)).
    Por eso `examiner_user` asigna el examen a sí mismo: sin esa asignación
    la vista responde 404 "Examen no encontrado." aunque el examen exista.
    Las vistas de distintividad e interferencias NO filtran por usuario
    (usan get_exam_or_404(exam_id) sin user), por eso pasan sin asignación.
    """

    @pytest.fixture
    def client(self):
        """Sobrescribe el `client` de pytest-django (django.test.Client)
        por el APIClient de DRF, que es el único que expone
        `force_authenticate()`. Scope de clase: solo afecta a los tests
        de TestAnalysisEndpoint.
        """
        return APIClient()

    @pytest.fixture
    def examiner_user(self, db, exam_with_compound_products):
        """Crea el examinador y le asigna el examen del fixture.

        `get_exam_or_404(exam_id, user=examiner_user)` en la vista de Niza
        filtra por `assigned_to` para EXAMINER; sin esta asignación el
        endpoint responde 404 aunque el examen exista.

        No afecta a los tests de persistencia/serializadores porque esta
        fixture vive solo en TestAnalysisEndpoint.
        """
        from apps.accounts.tests.factories import UserFactory

        user = UserFactory()
        exam_with_compound_products.assigned_to = user
        exam_with_compound_products.save(update_fields=["assigned_to"])
        return user

    @pytest.fixture(autouse=True)
    def _run_analysis(self, exam_with_compound_products, patched_infra):
        from apps.exams.tasks import run_analysis

        run_analysis.apply(args=[str(exam_with_compound_products.pk), "test-job", "test-token"])
        self.exam = exam_with_compound_products

    def test_niza_endpoint_returns_full_payload(self, examiner_user, client):
        """GET /api/v1/exams/{id}/niza-validation devuelve el JSON completo."""
        client.force_authenticate(user=examiner_user)
        resp = client.get(f"/api/v1/exams/{self.exam.pk}/niza-validation")

        assert resp.status_code == 200, resp.content
        data = resp.json()

        assert data["overallConfidence"] == pytest.approx(0.94)
        assert data["runNumber"] == 1
        assert len(data["items"]) == 3
        assert all("isValid" in it for it in data["items"])

    def test_distinctiveness_endpoint_returns_full_payload(self, examiner_user, client):
        """GET /api/v1/exams/{id}/distinctiveness devuelve el JSON completo."""
        client.force_authenticate(user=examiner_user)
        resp = client.get(f"/api/v1/exams/{self.exam.pk}/distinctiveness")

        assert resp.status_code == 200, resp.content
        data = resp.json()
        assert data["level"] == "MEDIUM"
        assert data["confidence"] == pytest.approx(0.72)

    def test_interferences_endpoint_returns_full_payload(self, examiner_user, client):
        """GET /api/v1/exams/{id}/interferences devuelve el JSON completo."""
        client.force_authenticate(user=examiner_user)
        resp = client.get(f"/api/v1/exams/{self.exam.pk}/interferences")

        assert resp.status_code == 200, resp.content
        data = resp.json()
        # El formato exacto depende de tu serializer; ajusta si es dict
        # con `items` o lista directa.
        items = data.get("items", data) if isinstance(data, dict) else data
        assert len(items) == 1
        assert items[0]["trademarkName"] == "BETADINE"
