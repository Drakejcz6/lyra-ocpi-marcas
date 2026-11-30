"""Pruebas del dictamen: generación IA, edición humana y exportación PDF."""

from typing import cast

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.dictamen.models import DraftDictamen, GeneratedBy, Recommendation
from apps.exams.models import Exam

pytestmark = pytest.mark.django_db

DRAFT_URL = "/api/v1/exams/{exam_id}/draft"
PDF_URL = "/api/v1/exams/{exam_id}/draft/pdf"

# WeasyPrint puede fallar de dos formas distintas al importarse:
#   1. ImportError  -> el paquete no está instalado.
#   2. OSError      -> el paquete está instalado pero sus DLLs nativas
#                      (pango/gobject/gtk3) no son cargables. En Windows es
#                      típico cuando Tesseract-OCR pone su propia copia de
#                      libgobject-2.0-0.dll en PATH antes que un GTK3 válido
#                      (error 0x7e = "no se encuentra el módulo especificado").
# En ambos casos los tests que requieren PDF se saltan; el resto de la suite
# de dictamen se ejecuta con normalidad.
WEASYPRINT_DISPONIBLE = True
try:  # pragma: no cover - depende del servidor
    import weasyprint  # noqa: F401
except (ImportError, OSError):  # pragma: no cover
    WEASYPRINT_DISPONIBLE = False

skip_pdf = pytest.mark.skipif(
    not WEASYPRINT_DISPONIBLE,
    reason=(
        "weasyprint no está instalado o sus DLLs nativas (pango/gobject) "
        "no son cargables en este servidor"
    ),
)


def test_generate_201_con_recomendacion_coherente(
    examiner_client: APIClient, analyzed_exam: Exam
) -> None:
    """POST /draft (201) -> DraftDictamen con recomendación coherente con el análisis."""
    response = examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk))
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "examId",
        "version",
        "confidence",
        "conclusion",
        "legalBasis",
        "analysis",
        "recommendation",
        "generatedAt",
        "editedAt",
        "editedBy",
        "isFrozen",
    }
    assert body["recommendation"] in {"APPROVE", "REJECT", "OBSERVE"}
    assert body["examId"] == str(analyzed_exam.pk)
    assert body["version"] == 1
    assert body["editedBy"] is None
    assert body["isFrozen"] is False  # examen sin decisión: editable
    assert body["conclusion"]
    assert body["legalBasis"]


def test_recommendation_coherente_con_interferencia_alta(
    examiner_client: APIClient, examiner_user: User
) -> None:
    """Recomendación REJECT si el análisis real detectó interferencia >=80.

    'CAFE CUBANO' (cl. 30) produce una interferencia >=80 con el stub
    (verificado empíricamente: max 85/100), por lo que el dictamen debe ser
    REJECT de forma determinista.
    """
    from apps.common.jobs import create_job
    from apps.exams.tasks import run_analysis
    from apps.exams.tests.factories import ExamFactory

    exam = cast(
        Exam,
        ExamFactory(trademark_name="CAFE CUBANO", niza_class=30, products=[("Café molido", 30)]),
    )
    run_analysis(str(exam.pk), create_job("Análisis"))
    response = examiner_client.post(DRAFT_URL.format(exam_id=exam.pk))
    assert response.status_code == 201
    exam.refresh_from_db()
    max_score = max(i.score for i in exam.interferences.all())
    assert max_score >= 80
    assert response.json()["recommendation"] == "REJECT"


def test_patch_marca_humano_y_edited_by(
    examiner_client: APIClient, examiner_user: User, analyzed_exam: Exam
) -> None:
    """PATCH /draft -> generatedBy=HUMANO, editedBy username y 200."""
    examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk))
    response = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk),
        {"conclusion": "Conclusión revisada por el examinador.", "recommendation": "OBSERVE"},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["conclusion"] == "Conclusión revisada por el examinador."
    assert body["recommendation"] == "OBSERVE"
    assert body["editedBy"] == examiner_user.username
    assert body["editedAt"] is not None
    draft = DraftDictamen.objects.get(exam=analyzed_exam)
    assert draft.generated_by == GeneratedBy.HUMANO


def test_patch_sin_draft_404(examiner_client: APIClient, exam: Exam) -> None:
    response = examiner_client.patch(
        DRAFT_URL.format(exam_id=exam.pk), {"conclusion": "x"}, format="json"
    )
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_regeneracion_incrementa_version(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """POST -> PATCH -> POST -> versiones 1, 2 y 3 (P2.11: cada PATCH versiona).

    Desde el hallazgo P2.11 el PATCH humano TAMBIÉN crea una versión (v2) y
    la regeneración IA continúa la serie (v3) con autoría restablecida a IA.
    """
    first = examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk)).json()
    edited = examiner_client.patch(
        DRAFT_URL.format(exam_id=analyzed_exam.pk), {"conclusion": "Editado"}, format="json"
    ).json()
    second = examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk)).json()
    assert first["version"] == 1
    assert edited["version"] == 2  # cada PATCH crea versión (P2.11)
    assert second["version"] == 3
    assert second["editedBy"] is None  # regenerada por IA


def test_generate_sin_analisis_409(examiner_client: APIClient, exam: Exam) -> None:
    """Sin análisis completo -> 409 ANALYSIS_INCOMPLETE."""
    response = examiner_client.post(DRAFT_URL.format(exam_id=exam.pk))
    assert response.status_code == 409
    assert response.json()["details"]["reason"] == "ANALYSIS_INCOMPLETE"


@skip_pdf
def test_pdf_bytes(examiner_client: APIClient, analyzed_exam: Exam) -> None:
    """GET /draft/pdf con weasyprint -> bytes %PDF y cabecera de descarga."""
    examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk))
    response = examiner_client.get(PDF_URL.format(exam_id=analyzed_exam.pk))
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith("attachment")
    assert response.content.startswith(b"%PDF")


@skip_pdf
def test_pdf_409_power_invalid_para_aprove(
    examiner_client: APIClient, bad_power_exam: Exam
) -> None:
    """Regla 10: dictamen APPROVE con poder ERROR -> 409 POWER_INVALID."""
    from apps.common.jobs import create_job
    from apps.exams.tasks import run_analysis

    run_analysis(str(bad_power_exam.pk), create_job("Análisis"))
    # El stub recomendaría OBSERVE ante el poder ERROR; se fuerza APPROVE para
    # probar la guardia de exportación del PDF.
    DraftDictamen.objects.create(
        exam=bad_power_exam,
        conclusion="Se propone aprobar (fORZADO para probar la guardia).",
        legal_basis=["Decreto-Ley No. 68/1991"],
        analysis="",
        recommendation=Recommendation.APPROVE,
        confidence=90.0,
    )
    response = examiner_client.get(PDF_URL.format(exam_id=bad_power_exam.pk))
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "CONFLICT"
    assert body["details"]["reason"] == "POWER_INVALID"


@skip_pdf
def test_pdf_sin_draft_404(examiner_client: APIClient, exam: Exam) -> None:
    response = examiner_client.get(PDF_URL.format(exam_id=exam.pk))
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_pdf_501_si_weasyprint_no_importable(
    examiner_client: APIClient, analyzed_exam: Exam, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin weasyprint el servidor responde 501 {code: SERVER}."""
    import sys

    examiner_client.post(DRAFT_URL.format(exam_id=analyzed_exam.pk))
    monkeypatch.setitem(
        sys.modules, "weasyprint", None
    )  # `from weasyprint import ...` -> ImportError
    response = examiner_client.get(PDF_URL.format(exam_id=analyzed_exam.pk))
    assert response.status_code == 501
    assert response.json()["code"] == "SERVER"
