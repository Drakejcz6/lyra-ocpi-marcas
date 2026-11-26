"""Pruebas de la política de retención de datos (hallazgo P2.5).

- Feedback ya consumido por el entrenamiento que sale de la ventana
  RETENTION_FEEDBACK_DAYS (5 años) se ANONIMIZA (justification -> "[purged]"
  + marca anonymized_at), NUNCA se borra.
- El feedback reciente o aún no usado en entrenamiento NO se toca.
- AuditEvent es append-only: la purga jamás elimina eventos (solo REGISTRA
  el evento FEEDBACK_RETENTION_PURGED en la misma transacción).
"""

from datetime import timedelta
from typing import cast

import pytest
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.exams.models import Exam
from apps.exams.tests.factories import ExamFactory
from apps.feedback.models import Feedback
from apps.feedback.services import PURGED_JUSTIFICATION, purge_old_feedback

pytestmark = pytest.mark.django_db


def _feedback_old(*, days: int, used: bool) -> Feedback:
    """Feedback con `created_at` retrocedido `days` días (ventana de purga)."""
    feedback = Feedback.objects.create(
        exam=cast(Exam, ExamFactory()),
        decision_type="accept",
        justification="Datos personales del solicitante: Juan Pérez, NIT 123.",
        used_in_training=used,
    )
    retro = timezone.now() - timedelta(days=days)
    Feedback.objects.filter(pk=feedback.pk).update(created_at=retro)
    feedback.refresh_from_db()
    return feedback


def test_purge_feedback_old() -> None:
    """Feedback antiguo ya consumido -> anonimizado (dry-run informa primero).

    Secuencia: (1) dry-run cuenta el candidato SIN tocarlo; (2) la ejecución
    real anonimiza justification -> "[purged]" y marca anonymized_at; (3) la
    fila PERSISTE (no hay borrado: solo minimización de PII).
    """
    viejo = _feedback_old(days=1826, used=True)

    report_dry = purge_old_feedback(dry_run=True)
    assert report_dry.scope == "feedback"
    assert report_dry.dry_run is True
    assert report_dry.candidates == 1
    assert report_dry.affected == 0

    report = purge_old_feedback(dry_run=False)
    assert report.candidates == 1
    assert report.affected == 1

    viejo.refresh_from_db()
    assert viejo.justification == PURGED_JUSTIFICATION == "[purged]"
    assert viejo.anonymized_at is not None
    assert viejo.used_in_training is True
    # La fila NO se elimina: se preservan los agregados del entrenamiento.
    assert Feedback.objects.filter(pk=viejo.pk).exists()

    # Idempotente: una segunda pasada no encuentra candidatos.
    assert purge_old_feedback(dry_run=False).affected == 0


def test_purge_does_not_touch_recent() -> None:
    """Feedback reciente (o antiguo sin usar en entrenamiento) NO se anonimiza."""
    reciente_usado = _feedback_old(days=10, used=True)
    viejo_sin_usar = _feedback_old(days=3650, used=False)

    report = purge_old_feedback(dry_run=False)
    assert report.affected == 0
    assert report.candidates == 0

    reciente_usado.refresh_from_db()
    viejo_sin_usar.refresh_from_db()
    assert reciente_usado.justification.startswith("Datos personales")
    assert reciente_usado.anonymized_at is None
    # El feedback aún no consumido puede alimentar un futuro batch: completo.
    assert viejo_sin_usar.justification.startswith("Datos personales")
    assert viejo_sin_usar.anonymized_at is None


def test_purge_never_deletes_audit() -> None:
    """La purga NUNCA borra AuditEvent: append-only, ni siquiera con ventana.

    Se fija RETENTION_AUDIT_EVENT_DAYS=1 (configuración "peligrosa") para
    probar que el servicio de retención la IGNORA: los ids de eventos previos
    siguen presentes tras la purga, la fila solo CRECE (evento
    FEEDBACK_RETENTION_PURGED) y el Feedback tampoco se borra.
    """
    from django.test import override_settings

    viejo = _feedback_old(days=1826, used=True)
    ids_previos = list(AuditEvent.objects.values_list("pk", flat=True))
    total_previo = AuditEvent.objects.count()

    with override_settings(RETENTION_AUDIT_EVENT_DAYS=1):
        purge_old_feedback(dry_run=False)

    # Ningún evento fue eliminado ni alterado.
    assert AuditEvent.objects.count() == total_previo + 1
    for event_id in ids_previos:
        assert AuditEvent.objects.filter(pk=event_id).exists()
    nuevo = AuditEvent.objects.exclude(pk__in=ids_previos)
    assert nuevo.get().action == "FEEDBACK_RETENTION_PURGED"

    # El feedback también persiste (anonimizado, no borrado).
    viejo.refresh_from_db()
    assert Feedback.objects.filter(pk=viejo.pk).exists()
    assert viejo.justification == PURGED_JUSTIFICATION


def test_purge_comando_gestion_dry_run_por_defecto(capsys) -> None:  # type: ignore[no-untyped-def]
    """`manage.py purge_old_feedback` SIN --no-dry-run es SEGURO: solo informa."""
    from django.core.management import call_command

    _feedback_old(days=1826, used=True)
    call_command("purge_old_feedback")
    salida = capsys.readouterr().out
    assert '"dry_run": true' in salida
    assert '"candidates": 1' in salida
    assert '"affected": 0' in salida
    feedback = Feedback.objects.get()
    assert feedback.justification.startswith("Datos personales")  # intacto
