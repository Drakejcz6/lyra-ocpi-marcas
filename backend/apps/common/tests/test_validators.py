"""Pruebas de validación profunda de archivos subidos (hallazgo P2.3).

Nivel de servicio: `validate_upload_file` / `detect_mime` (magic bytes vía
libmagic, coherencia extensión/MIME declarado, tamaño UPLOAD_MAX_MB) y el
traductor de validadores de modelo `validate_document_file`.
Los tests de integración HTTP viven en apps/batch/tests/test_batch_upload_validation.py.
"""

from typing import Any

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.common.exceptions import ApiError
from apps.common.validators import detect_mime, validate_document_file, validate_upload_file

_MIN_PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
_MIN_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01" b"\x08\x02\x00\x00\x00"
)
_MIN_JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x01\x00\x01\x00\x00"
_EXE = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff" * 4


def _upload(name: str, payload: bytes, content_type: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, payload, content_type=content_type)


# ------------------------------------------------------------ detect_mime --


@pytest.mark.parametrize(
    "payload,expected",
    [
        (_MIN_PDF, "application/pdf"),
        (_MIN_PNG, "image/png"),
        (_MIN_JPG, "image/jpeg"),
        (_EXE, "application/x-dosexec"),
        (b"\x00\x01\x02\x03basura-binaria", "application/octet-stream"),
    ],
)
def test_detect_mime_por_contenido_real(payload: bytes, expected: str) -> None:
    """libmagic clasifica por firma, no por extensión."""
    assert detect_mime(payload) == expected


def test_detect_mime_fallback_firmas_sin_libmagic(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin libmagic la tabla de firmas mínimas mantiene la semántica.

    Fallback documentado (apps/common/validators.py): detecta los 3 formatos
    permitidos por firma exacta y rechaza el resto como octet-stream.
    """
    monkeypatch.setattr("apps.common.validators._magic", None)
    assert detect_mime(_MIN_PDF) == "application/pdf"
    assert detect_mime(_MIN_PNG) == "image/png"
    assert detect_mime(_MIN_JPG) == "image/jpeg"
    assert detect_mime(_EXE) == "application/octet-stream"


# ------------------------------------------------------ validate_upload_file --


@pytest.mark.parametrize(
    "name,payload,content_type",
    [
        ("solicitud.pdf", _MIN_PDF, "application/pdf"),
        ("logo.png", _MIN_PNG, "image/png"),
        ("poder.jpg", _MIN_JPG, "image/jpeg"),
        ("poder.jpeg", _MIN_JPG, "image/jpeg"),  # variante aceptada del JPEG
    ],
)
def test_formatos_permitidos_aceptados(name: str, payload: bytes, content_type: str) -> None:
    """PDF/PNG/JPEG reales pasan y devuelven el MIME detectado."""
    detected = validate_upload_file(_upload(name, payload, content_type))
    assert detected in {"application/pdf", "image/png", "image/jpeg"}


def test_exe_disfrazado_de_pdf_rechazado() -> None:
    """PE/EXE rotulado application/pdf: el magic bytes manda sobre el cliente."""
    with pytest.raises(ApiError) as excinfo:
        validate_upload_file(_upload("trojan.pdf", _EXE, "application/pdf"))
    assert excinfo.value.code == "INVALID_FILE_TYPE"
    assert excinfo.value.status_code == 400


def test_png_renombrado_a_pdf_rechazado_por_extension() -> None:
    """Contenido PNG permitido, extensión .pdf: incoherencia -> rechazo."""
    with pytest.raises(ApiError) as excinfo:
        validate_upload_file(_upload("imagen.pdf", _MIN_PNG, "application/pdf"))
    assert excinfo.value.code == "INVALID_FILE_TYPE"
    assert "extensión" in excinfo.value.message


def test_mime_declarado_mentiroso_rechazado() -> None:
    """PNG con .png correcto pero Content-Type declarado application/pdf."""
    with pytest.raises(ApiError) as excinfo:
        validate_upload_file(_upload("imagen.png", _MIN_PNG, "application/pdf"))
    assert excinfo.value.code == "INVALID_FILE_TYPE"
    assert "declarado" in excinfo.value.message


def test_mime_generico_octet_stream_no_rechaza() -> None:
    """Clientes que no reconocen la extensión envían octet-stream: no es mentira."""
    detected = validate_upload_file(_upload("solicitud.pdf", _MIN_PDF, "application/octet-stream"))
    assert detected == "application/pdf"


def test_archivo_corrupto_rechazado() -> None:
    """Binario arbitrario con nombre .pdf: sin firma PDF -> rechazo."""
    corrupto = bytes(range(256)) * 4
    with pytest.raises(ApiError) as excinfo:
        validate_upload_file(_upload("danado.pdf", corrupto, "application/pdf"))
    assert excinfo.value.code == "INVALID_FILE_TYPE"


def test_archivo_vacio_rechazado() -> None:
    with pytest.raises(ApiError) as excinfo:
        validate_upload_file(_upload("vacio.pdf", b"", "application/pdf"))
    assert excinfo.value.code == "INVALID_FILE_TYPE"


def test_archivo_oversize_rechazado() -> None:
    """Tamaño sobre UPLOAD_MAX_MB -> VALIDATION (configurable por entorno)."""
    grande = _MIN_PDF + b"\n%" * (1024 * 1024 + 64)  # ~1 MB con UPLOAD_MAX_MB=1
    with override_settings(UPLOAD_MAX_MB=1), pytest.raises(ApiError) as excinfo:
        validate_upload_file(_upload("grande.pdf", grande, "application/pdf"))
    assert excinfo.value.code == "VALIDATION"
    assert "1 MB" in excinfo.value.message


def test_stream_queda_en_posicion_cero_tras_validar() -> None:
    """La validación debe poder re-lecturas posteriores (serializer/proceso)."""
    uploaded = _upload("solicitud.pdf", _MIN_PDF, "application/pdf")
    validate_upload_file(uploaded)
    assert uploaded.read(5) == b"%PDF-"


# -------------------------------------------------- validate_document_file --


def test_validador_de_modelo_traduce_a_validation_error() -> None:
    """El validador del FileField lanza ValidationError de Django (contrato)."""
    with pytest.raises(DjangoValidationError):
        validate_document_file(_upload("trojan.pdf", _EXE, "application/pdf"))


def test_validador_de_modelo_acepta_pdf_valido() -> None:
    validate_document_file(_upload("poder.pdf", _MIN_PDF, "application/pdf"))


@pytest.mark.parametrize("vacio", [None, ""])
def test_validador_de_modelo_ignora_campo_sin_archivo(vacio: Any) -> None:
    """`document` es null/blank: sin archivo no hay nada que validar."""
    validate_document_file(vacio)
