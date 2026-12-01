"""Smoke test del extractor contra el PDF real ``1143536.pdf``.

Requiere el archivo en ``backend/tests/fixtures/1143536.pdf`` (o ajustar ruta).
"""

from pathlib import Path

import pytest

from apps.common.pdf_text import extract_text
from apps.exams.import_extractors import extract_application

FIXTURE = Path(__file__).parent / "fixtures" / "1143536.pdf"


@pytest.mark.skipif(not FIXTURE.exists(), reason="Falta 1143536.pdf")
def test_extract_application_real_pdf():
    text, _ = extract_text(FIXTURE)
    assert text, "extract_text devolvió vacío: el PDF no se pudo leer"

    out = extract_application(text)

    # Obligatorios: si fallan, el extractor no puede importar este PDF.
    assert out.file_number, f"file_number no extraído. Issues: {out.issues}"
    assert out.applicants, f"applicants no extraídos. Issues: {out.issues}"

    # Co-titularidad conocida del 1143536.pdf: SOFTEL + INGENIUS SURL.
    names = " ".join(a.name.upper() for a in out.applicants)
    assert "SOFTEL" in names
    assert "INGENIUS" in names
