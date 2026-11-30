"""Tests del script de entrenamiento — solo la capa de datos, NO el training.

El entrenamiento real (Trainer de HuggingFace) es lento y se ejecuta fuera
de la suite. Aquí verificamos que el dataset se construye correctamente y
que el formato del texto coincide EXACTAMENTE con el del motor, para evitar
train/serve skew.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.distinctiveness.models import (
    DistinctivenessFeedbackType,
    DistinctivenessLevel,
    DistinctivenessResult,
)
from apps.distinctiveness.services import record_feedback
from apps.exams.models import Applicant, Exam, ExamProduct


# =============================================================================
# Cargador del script (una sola fuente de verdad para todos los tests)
# =============================================================================


def _load_script_namespace() -> dict:
    """Carga ``scripts/train_distinctiveness_bert.py`` como namespace.

    Usa ``runpy.run_path`` con ``run_name`` distinto de ``"__main__"`` para
    que el bloque ``if __name__ == "__main__": sys.exit(main())`` no se
    ejecute. Da errores claros si el archivo no existe.

    ``parents[2]`` desde ``tests/ai_engine/test_train_script.py`` apunta a
    ``backend/``, donde vive la carpeta ``scripts/``.
    """
    import runpy

    script_path = Path(__file__).resolve().parents[2] / "scripts" / "train_distinctiveness_bert.py"
    if not script_path.is_file():
        pytest.fail(
            f"Script no encontrado: {script_path}\n"
            "Verifica que exista en backend/scripts/train_distinctiveness_bert.py"
        )
    return runpy.run_path(str(script_path), run_name="train_script_module")


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def exam_with_result(db):
    """Examen con DistinctivenessResult persistido."""
    applicant = Applicant.objects.create(name="Train Corp", country="CU")
    exam = Exam.objects.create(
        file_number="EXP-TRAIN-001",
        trademark_name="Zapatos Deportivos",
        sign_type="WORD",
        sign_description="Calzado para correr",
        niza_class=25,
        applicant=applicant,
        filed_at="2026-01-01",
    )
    ExamProduct.objects.create(exam=exam, term="zapatos", niza_class=25)
    DistinctivenessResult.objects.create(
        exam=exam,
        level=DistinctivenessLevel.LOW,
        is_generic=False,
        is_descriptive=True,
        is_lacking=True,
        confidence=0.85,
        explanation="x",
        normative_reference="Art. 16.1(c) Decreto-Ley 103/2025",
        suggestions=[],
    )
    return exam


# =============================================================================
# Consistencia train/serve: el formato del texto
# =============================================================================


class TestFormatConsistency:
    def test_script_format_matches_engine(self, ctx_descriptive, engine_no_models):
        """El texto de entrenamiento debe coincidir con el de inferencia.

        Si este test falla, el modelo rendirá mal en producción aunque
        en validación parezca excelente (train/serve skew).
        """
        ns = _load_script_namespace()

        script_text = ns["_format_input_text"](
            ctx_descriptive.trademark_name,
            ctx_descriptive.sign_description,
            list(ctx_descriptive.products),
        )
        engine_text = engine_no_models._build_distinctiveness_text(ctx_descriptive)

        assert script_text == engine_text, (
            "TRAIN/SERVE SKEW: el script y el motor generan textos distintos.\n"
            f"Script: {script_text!r}\n"
            f"Engine: {engine_text!r}"
        )

    def test_format_with_dataclass_products(self, engine_no_models):
        """Ambos deben aceptar dataclasses, no solo tuplas."""
        from dataclasses import dataclass

        from apps.ai_engine.interfaces import SignContext

        @dataclass(frozen=True)
        class Product:
            term: str
            niza_class: int

        ns = _load_script_namespace()

        ctx = SignContext(
            exam_id="x",
            file_number="x",
            trademark_name="M",
            sign_type="WORD",
            sign_description="D",
            niza_class=25,
            products=(Product(term="zapatos", niza_class=25),),
        )
        script_text = ns["_format_input_text"](
            ctx.trademark_name, ctx.sign_description, list(ctx.products)
        )
        engine_text = engine_no_models._build_distinctiveness_text(ctx)
        assert script_text == engine_text


# =============================================================================
# Construcción del dataset
# =============================================================================


class TestBuildDataset:
    @pytest.mark.django_db
    def test_empty_db_returns_empty_stats(self, transactional_db):
        ns = _load_script_namespace()
        stats = ns["build_dataset"]()
        assert stats.n == 0

    @pytest.mark.django_db
    def test_single_feedback_produces_sample(self, exam_with_result):
        record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.CORRECT,
            corrected_level=DistinctivenessLevel.MEDIUM,
            corrected_is_generic=False,
            corrected_is_descriptive=False,
        )
        ns = _load_script_namespace()
        stats = ns["build_dataset"]()

        assert stats.n == 1
        sample = stats.samples[0]
        assert sample.label == ns["LEVEL_TO_INT"]["MEDIUM"]
        assert sample.weight == pytest.approx(3.0)  # CORRECT
        assert "Zapatos Deportivos" in sample.text

    @pytest.mark.django_db
    def test_latest_feedback_wins(self, exam_with_result):
        # 2 feedbacks para el mismo examen
        record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.ACCEPT,
            corrected_level=DistinctivenessLevel.LOW,
            corrected_is_generic=False,
            corrected_is_descriptive=True,
        )
        record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.CORRECT,
            corrected_level=DistinctivenessLevel.HIGH,
            corrected_is_generic=False,
            corrected_is_descriptive=False,
        )
        ns = _load_script_namespace()
        stats = ns["build_dataset"]()

        # Solo debe aparecer la más reciente (HIGH con weight 3.0)
        assert stats.n == 1
        assert stats.samples[0].label == ns["LEVEL_TO_INT"]["HIGH"]

    @pytest.mark.django_db
    def test_class_distribution(self, exam_with_result, db):
        # Crear 2 exámenes más con labels distintos
        for i, level in enumerate([DistinctivenessLevel.NONE, DistinctivenessLevel.LOW]):
            applicant = Applicant.objects.create(name=f"App {i}", country="CU")
            e = Exam.objects.create(
                file_number=f"EXP-DIST-{i}",
                trademark_name=f"M{i}",
                sign_type="WORD",
                niza_class=25,
                applicant=applicant,
                filed_at="2026-01-01",
            )
            ExamProduct.objects.create(exam=e, term="x", niza_class=25)
            DistinctivenessResult.objects.create(
                exam=e,
                level=level,
                is_generic=(level == "NONE"),
                is_descriptive=(level == "LOW"),
                is_lacking=(level in ("NONE", "LOW")),
                confidence=0.5,
                explanation="",
                normative_reference="",
                suggestions=[],
            )
            record_feedback(
                exam=e,
                examiner=None,
                feedback_type=DistinctivenessFeedbackType.ACCEPT,
                corrected_level=level,
                corrected_is_generic=(level == "NONE"),
                corrected_is_descriptive=(level == "LOW"),
            )
        # El primer examen: CORRECT → MEDIUM
        record_feedback(
            exam=exam_with_result,
            examiner=None,
            feedback_type=DistinctivenessFeedbackType.CORRECT,
            corrected_level=DistinctivenessLevel.MEDIUM,
            corrected_is_generic=False,
            corrected_is_descriptive=False,
        )

        ns = _load_script_namespace()
        stats = ns["build_dataset"]()
        dist = stats.class_distribution()
        assert dist["NONE"] == 1
        assert dist["LOW"] == 1
        assert dist["MEDIUM"] == 1
        assert dist["HIGH"] == 0


# =============================================================================
# CLI (dry-run)
# =============================================================================


class TestDryRunCLI:
    @pytest.mark.django_db
    def test_dry_run_exits_zero_with_empty_db(self, transactional_db, monkeypatch):
        monkeypatch.setattr("sys.argv", ["train_distinctiveness_bert.py", "--dry-run"])
        ns = _load_script_namespace()
        assert ns["main"]() == 0
