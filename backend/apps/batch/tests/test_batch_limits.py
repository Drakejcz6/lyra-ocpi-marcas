"""Pruebas de los límites de operación de lotes (hallazgo P2.4).

Cubre el contrato del hallazgo: rechazo por CANTIDAD (BATCH_MAX_FILES), por
TAMAÑO TOTAL (BATCH_MAX_TOTAL_MB), aislamiento por archivo (un fallo no aborta
el lote -> PARTIAL) y timeout del presupuesto de tiempo
(BATCH_TASK_TIMEOUT_SECONDS -> PARTIAL con detalle BATCH_TIMEOUT por archivo).

La ventana de límites se estrecha con override_settings (los settings se leen
en tiempo de llamada en `assert_batch_limits`, apps/batch/services.py), de
modo que las pruebas no dependen de valores absolutos de producción.
"""

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.batch import tasks as batch_tasks
from apps.batch.models import BatchItemState, BatchJob, BatchState
from apps.batch.services import create_batch

pytestmark = pytest.mark.django_db

BATCH_URL = "/api/v1/batch"

_MIN_PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"


def _key() -> str:
    """Clave Idempotency-Key nueva por llamada (obligatoria en POST /batch)."""
    import uuid

    return str(uuid.uuid4())


def _pdf_of_size(size_bytes: int) -> bytes:
    """PDF mínimo relleno hasta el tamaño pedido (firma %PDF- preservada)."""
    return _MIN_PDF + b"\n%" * max(0, (size_bytes - len(_MIN_PDF)) // 2)


def test_batch_exceeds_files_rejected(
    examiner_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lote con más archivos que BATCH_MAX_FILES -> 400 BATCH_TOO_MANY_FILES.

    BATCH_MAX_FILES solo puede ENDURECER el techo duro del contrato (10), así
    que la prueba lo estrecha a 3 (override) y envía 4: el rechazo corre en
    `assert_batch_limits` (frontera única) sin crear BatchJob.
    """
    archivos = [
        SimpleUploadedFile(f"solicitud-{i:02d}.pdf", _MIN_PDF, content_type="application/pdf")
        for i in range(1, 5)  # 4 archivos > BATCH_MAX_FILES=3
    ]
    with override_settings(BATCH_MAX_FILES=3):
        response = examiner_client.post(
            BATCH_URL,
            {"files": archivos},
            format="multipart",
            headers={"Idempotency-Key": _key()},
        )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION"
    assert body["details"]["reason"] == "BATCH_TOO_MANY_FILES"
    assert body["details"]["maxFiles"] == 3
    assert body["details"]["received"] == 4
    assert BatchJob.objects.count() == 0


def test_batch_exceeds_total_size(examiner_client: APIClient) -> None:
    """Suma de tamaños sobre BATCH_MAX_TOTAL_MB -> 400 BATCH_TOTAL_TOO_LARGE.

    Dos PDFs de 600 KB (cada uno bajo BATCH_MAX_FILE_MB=5) superan el total
    de 1 MB: la regla de TOTAL corre después de la por archivo (orden barato
    primero) y NO se consume cuota ni se crea BatchJob.
    """
    contenido = _pdf_of_size(600 * 1024)
    archivos = [
        SimpleUploadedFile("pesado-01.pdf", contenido, content_type="application/pdf"),
        SimpleUploadedFile("pesado-02.pdf", contenido, content_type="application/pdf"),
    ]
    with override_settings(BATCH_MAX_TOTAL_MB=1, BATCH_MAX_FILE_MB=5):
        response = examiner_client.post(
            BATCH_URL,
            {"files": archivos},
            format="multipart",
            headers={"Idempotency-Key": _key()},
        )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION"
    assert body["details"]["reason"] == "BATCH_TOTAL_TOO_LARGE"
    assert BatchJob.objects.count() == 0


def test_batch_partial_on_file_error(
    examiner_client: APIClient, examiner_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un archivo que falla NO aborta el lote: PARTIAL con detalle por archivo.

    La sub-tarea `process_batch_file` aísla cada archivo con su propio
    try/except: el ítem fallido queda FAILED con el mensaje y el lote termina
    PARTIAL (éxitos y fallos mezclados), reanudable por diseño.
    """
    import apps.exams.tasks as exams_tasks

    job = create_batch(file_names=["archivo-01.pdf", "archivo-02.pdf"], created_by=examiner_user)

    original = exams_tasks.run_analysis

    def run_analysis_flaky(exam_id: str, analysis_job_id: str) -> None:
        """Falla SOLO el primer archivo del lote (por file_number)."""
        from apps.exams.models import Exam

        exam = Exam.objects.get(pk=exam_id)
        if exam.file_number.endswith("-01"):
            raise RuntimeError("Fallo simulado del archivo 01")
        original(exam_id, analysis_job_id)
        return None

    monkeypatch.setattr(exams_tasks, "run_analysis", run_analysis_flaky)

    result = batch_tasks.process_batch.apply(args=[str(job.pk)])
    assert result.successful()

    job.refresh_from_db()
    assert job.status == BatchState.PARTIAL
    assert job.processed_files == 1
    assert job.failed_files == 1
    items = {item["file_name"]: item for item in job.results}
    assert items["archivo-01.pdf"]["status"] == BatchItemState.FAILED
    assert "Fallo simulado del archivo 01" in (items["archivo-01.pdf"]["error"] or "")
    assert items["archivo-02.pdf"]["status"] == BatchItemState.DONE
    assert items["archivo-02.pdf"]["exam_id"]


def test_batch_timeout_sets_partial(
    examiner_client: APIClient, examiner_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Timeout del presupuesto de tiempo -> PARTIAL con BATCH_TIMEOUT pendiente.

    El soft limit capturable lanza SoftTimeLimitExceeded: el padre marca los
    archivos no procesados como FAILED con detalle `BATCH_TIMEOUT` y finaliza
    el lote PARTIAL (los ya DONE permanecen intactos).
    """

    class _FakeFileTask:
        """Reemplazo del sub-task que agota el presupuesto en el 2.º archivo."""

        def __init__(self, real) -> None:  # type: ignore[no-untyped-def]
            self._real = real
            self.calls = 0

        def apply(self, args=None, **kwargs):  # type: ignore[no-untyped-def]
            self.calls += 1
            if self.calls >= 2:
                raise SoftTimeLimitExceeded()
            return self._real.apply(args=args, **kwargs)

    job = create_batch(file_names=["rapido-01.pdf", "lento-02.pdf"], created_by=examiner_user)
    monkeypatch.setattr(
        batch_tasks, "process_batch_file", _FakeFileTask(batch_tasks.process_batch_file)
    )

    batch_tasks.process_batch.apply(args=[str(job.pk)])

    job.refresh_from_db()
    assert job.status == BatchState.PARTIAL
    items = {item["file_name"]: item for item in job.results}
    assert items["rapido-01.pdf"]["status"] == BatchItemState.DONE
    assert items["lento-02.pdf"]["status"] == BatchItemState.FAILED
    assert "BATCH_TIMEOUT" in (items["lento-02.pdf"]["error"] or "")
    assert "Tiempo límite del lote excedido" in (items["lento-02.pdf"]["error"] or "")


def test_batch_json_path_aplica_limites_de_cantidad(api_client: APIClient) -> None:
    """La vía JSON {files: [names]} comparte la frontera `assert_batch_limits`.

    Se usa un cliente sin cuota agotada y un usuario real (el lote se crea con
    auditoría): 11 nombres exceden el techo duro del contrato (10) incluso sin
    override -> 400 VALIDATION sin BatchJob.
    """
    user = UserFactory(role="ADMIN", username="batch_json_admin")
    api_client.force_authenticate(user=user)
    nombres = [f"solicitud-{i:02d}.pdf" for i in range(1, 12)]  # 11 > techo duro 10
    response = api_client.post(
        BATCH_URL,
        {"files": nombres},
        format="json",
        headers={"Idempotency-Key": _key()},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION"
    assert body["details"]["reason"] == "BATCH_TOO_MANY_FILES"
    assert BatchJob.objects.count() == 0


def test_batch_file_too_large(examiner_client: APIClient) -> None:
    """Un SOLO archivo sobre BATCH_MAX_FILE_MB -> 400 BATCH_FILE_TOO_LARGE.

    La regla por archivo corre ANTES que la de total (orden barato primero):
    con BATCH_MAX_FILE_MB=1 y un PDF de 2 MB el rechazo es por archivo, no
    por total, y no se crea BatchJob ni se consume cuota.
    """
    contenido = _pdf_of_size(2 * 1024 * 1024)
    with override_settings(BATCH_MAX_FILE_MB=1, BATCH_MAX_TOTAL_MB=50):
        response = examiner_client.post(
            BATCH_URL,
            {
                "files": [
                    SimpleUploadedFile("enorme.pdf", contenido, content_type="application/pdf")
                ]
            },
            format="multipart",
            headers={"Idempotency-Key": _key()},
        )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "VALIDATION"
    assert body["details"]["reason"] == "BATCH_FILE_TOO_LARGE"
    assert body["details"]["maxFileMb"] == 1
    assert BatchJob.objects.count() == 0
