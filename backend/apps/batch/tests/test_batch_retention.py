"""Pruebas de la retención de resultados de lotes (hallazgo P2.5).

`purge_old_batch_results` elimina SOLO el registro operacional del lote
(`BatchJob` terminales fuera de la ventana `RETENTION_BATCH_RESULTS_DAYS`);
los Exámenes creados por el lote son registros de negocio y NO se tocan, y
`AuditEvent` es append-only (la purga se REGISTRA, jamás se borra).
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.audit.models import AuditEvent
from apps.batch.models import BatchJob
from apps.batch.services import create_batch, purge_old_batch_results
from apps.exams.models import Exam

pytestmark = pytest.mark.django_db


def _job_old(*, days: int) -> tuple[BatchJob, list[Exam]]:
    """BatchJob con `created_at` retrocedido y sus exámenes de negocio."""
    user = UserFactory(role="ADMIN", username="batch_retention_admin")
    job = create_batch(file_names=["viejo-01.pdf", "viejo-02.pdf"], created_by=user)
    exams = list(Exam.objects.filter(file_number__startswith="BATCH-"))
    assert len(exams) == 0  # create_batch solo crea el job; los exámenes nacen al procesar
    BatchJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(days=days))
    job.refresh_from_db()
    return job, exams


def test_purge_batch_results_dry_run_y_real() -> None:
    """Dry-run cuenta; la ejecución real elimina el lote viejo y audita."""
    from apps.batch.services import purge_old_batch_results as purge

    job, _ = _job_old(days=120)
    nuevo = create_batch(file_names=["nuevo-01.pdf"])
    ids_previos = list(AuditEvent.objects.values_list("pk", flat=True))

    report_dry = purge(dry_run=True)
    assert report_dry.scope == "batch_results"
    assert report_dry.dry_run is True
    assert report_dry.candidates == 1
    assert report_dry.affected == 0
    assert BatchJob.objects.filter(pk=job.pk).exists()  # dry-run no borra

    report = purge(dry_run=False)
    assert report.candidates == 1
    assert report.affected == 1
    assert not BatchJob.objects.filter(pk=job.pk).exists()  # eliminado
    assert BatchJob.objects.filter(pk=nuevo.pk).exists()  # dentro de ventana: intacto

    # La purga queda REGISTRADA en auditoría (append-only, solo crece).
    nuevos_eventos = AuditEvent.objects.exclude(pk__in=ids_previos)
    assert nuevos_eventos.count() == 1
    assert nuevos_eventos.get().action == "BATCH_RESULTS_PURGED"

    # Idempotente: segunda pasada sin candidatos.
    assert purge(dry_run=False).affected == 0


def test_purge_batch_no_toca_examenes_de_negocio() -> None:
    """Los Exámenes creados por el lote procesado NO se eliminan (negocio)."""

    user = UserFactory(role="ADMIN", username="batch_negocio_admin")
    job = create_batch(file_names=["procesado-01.pdf"], created_by=user)
    item_id = job.results[0]["id"]
    from apps.batch.tasks import process_batch_file

    process_batch_file.apply(args=[str(job.pk), item_id])
    job.refresh_from_db()
    exam_id = job.results[0]["exam_id"]
    assert exam_id  # el procesamiento creó el examen de negocio

    BatchJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(days=200))
    report = purge_old_batch_results(dry_run=False)
    assert report.affected == 1
    # El examen del lote PERSISTE: es registro de negocio, no resultado efímero.
    assert Exam.objects.filter(pk=exam_id).exists()
    assert not BatchJob.objects.filter(pk=job.pk).exists()


def test_purge_batch_results_comando_dry_run_por_defecto(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`manage.py purge_old_batch_results` SIN --no-dry-run es SEGURO: solo informa.

    Simetría con `purge_old_feedback`: el comando es seguro por defecto (dry-run
    informa candidates/affected) y la ejecución real exige --no-dry-run — la
    MISMA política que la tarea semanal de beat `purge_batch_results`.
    """
    from django.core.management import call_command

    user = UserFactory(role="ADMIN", username="batch_cmd_admin")
    job = create_batch(file_names=["cmd-01.pdf"], created_by=user)
    BatchJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(days=120))

    # 1) Dry-run por defecto: informa SIN borrar.
    call_command("purge_old_batch_results")
    salida = capsys.readouterr().out
    assert '"dry_run": true' in salida
    assert '"candidates": 1' in salida
    assert '"affected": 0' in salida
    assert BatchJob.objects.filter(pk=job.pk).exists()

    # 2) Ejecución real explícita: elimina el registro operacional del lote.
    call_command("purge_old_batch_results", "--no-dry-run")
    salida = capsys.readouterr().out
    assert '"dry_run": false' in salida
    assert '"affected": 1' in salida
    assert not BatchJob.objects.filter(pk=job.pk).exists()
