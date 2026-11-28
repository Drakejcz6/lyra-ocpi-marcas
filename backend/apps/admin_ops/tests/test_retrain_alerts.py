"""Pruebas de las alertas operativas MODEL_DEPLOY_ABORTED (hallazgo P2.6).

- Email a ADMIN_ALERT_EMAIL al abortar por la guardia de F1 (backend locmem:
  no hay SMTP real en pruebas).
- Sin alerta cuando el re-entrenamiento no aborta (SUCCESS/FAILED/PENDING).
- Idempotencia vía RetrainJob.alert_sent_at: reintentos del task o llamadas
  dobles nunca duplican la alerta (el envío se RECLAMA con un UPDATE
  condicional atómico sobre alert_sent_at IS NULL).
- Integración: `retrain_model` (guardia F1 forzada determinista) reclama la
  alerta tras persistir el AuditEvent.
"""

import pytest
from django.core import mail
from django.test import override_settings

from apps.admin_ops.models import RetrainJob, RetrainStatus, RetrainTrigger
from apps.admin_ops.services import notify_retrain_aborted

pytestmark = pytest.mark.django_db

_ALERT_SETTINGS = {
    "ADMIN_ALERT_EMAIL": "ops@ocpi.cu",
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
}


def _aborted_job() -> RetrainJob:
    """RetrainJob ABORTED por la guardia de F1 (listo para alertar)."""
    return RetrainJob.objects.create(
        trigger=RetrainTrigger.MANUAL,
        status=RetrainStatus.ABORTED,
        error_message="F1 degradado 0.72 < umbral 0.76",
    )


def test_alert_email_on_aborted_retrain() -> None:
    """Despliegue abortado -> UN email al operador y alert_sent_at marcado."""
    job = _aborted_job()
    with override_settings(**_ALERT_SETTINGS):
        enviada = notify_retrain_aborted(retrain_job_id=str(job.pk), new_f1=0.72, threshold=0.76)
    assert enviada is True
    assert len(mail.outbox) == 1
    mensaje = mail.outbox[0]
    assert mensaje.to == ["ops@ocpi.cu"]
    assert "[OCPI]" in mensaje.subject
    assert "abortado" in mensaje.subject.lower()
    assert "F1" in mensaje.body

    job.refresh_from_db()
    assert job.alert_sent_at is not None


def test_alert_not_sent_on_success() -> None:
    """Jobs no-ABORTED (SUCCESS/FAILED/PENDING) NO generan alerta ni email."""
    for status in (RetrainStatus.SUCCESS, RetrainStatus.FAILED, RetrainStatus.PENDING):
        job = RetrainJob.objects.create(trigger=RetrainTrigger.MANUAL, status=status)
        with override_settings(**_ALERT_SETTINGS):
            enviada = notify_retrain_aborted(retrain_job_id=str(job.pk))
        assert enviada is False, f"Estado {status} no debe alertar"
        job.refresh_from_db()
        assert job.alert_sent_at is None
    assert len(mail.outbox) == 0


def test_alert_idempotent() -> None:
    """Reintento del task (o doble llamada) NO duplica la alerta.

    La primera llamada reclama el envío (alert_sent_at) y manda el email; la
    segunda encuentra la marca puesta y devuelve False sin tocar los canales.
    """
    job = _aborted_job()
    with override_settings(**_ALERT_SETTINGS):
        primera = notify_retrain_aborted(retrain_job_id=str(job.pk), new_f1=0.72)
        segunda = notify_retrain_aborted(retrain_job_id=str(job.pk), new_f1=0.72)
    assert primera is True
    assert segunda is False
    assert len(mail.outbox) == 1  # exactamente UNA alerta

    job.refresh_from_db()
    assert job.alert_sent_at is not None


def test_alert_canal_email_silencioso_si_smtp_falla() -> None:
    """Un fallo del canal email NO revienta la alerta (best-effort).

    Con un backend SMTP inalcanzable, notify_retrain_aborted sigue retornando
    True (el reclamo y el log estructurado ocurrieron) y el fallo queda
    registrado como ALERT_SEND_FAILED; alert_sent_at ya está marcado, así que
    el reintento del task no re-alarma infinitamente.
    """
    job = _aborted_job()
    with override_settings(
        ADMIN_ALERT_EMAIL="ops@ocpi.cu",
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.invalido.ocpi.cu",
        EMAIL_PORT=2525,
        EMAIL_USE_TLS=False,
    ):
        enviada = notify_retrain_aborted(retrain_job_id=str(job.pk))
    assert enviada is True
    job.refresh_from_db()
    assert job.alert_sent_at is not None


def test_alert_registrada_tras_abort_en_tarea_retrain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Integración: guardia F1 aborta `retrain_model` -> alerta enviada.

    Se fuerza la degradación determinista (-0.10 de F1) parcheando
    random.Random del módulo de la tarea (misma técnica que
    test_retrain_abortado_por_f1_degradacion) y se verifica que la alerta fue
    reclamada DESPUÉS de persistir el AuditEvent de aborto.
    """
    from apps.admin_ops import tasks as admin_tasks
    from apps.admin_ops.services import create_retrain_job
    from apps.audit.models import AuditEvent
    from apps.model_registry.models import ModelVersion, VersionStatus

    ModelVersion.objects.create(version="v1.0.0", status=VersionStatus.ACTIVE, metrics={"f1": 0.90})

    class RngDegradado:
        """RNG controlado: siempre devuelve el mínimo permitido."""

        def __init__(self, seed):  # type: ignore[no-untyped-def]
            pass

        def uniform(self, a: float, b: float) -> float:
            return -0.10

    monkeypatch.setattr(admin_tasks.random, "Random", RngDegradado)

    job, lock_token = create_retrain_job("MANUAL", "prueba alerta abortada")
    with override_settings(**_ALERT_SETTINGS):
        admin_tasks.retrain_model(str(job.pk), "MANUAL", lock_token)

    job.refresh_from_db()
    assert job.status == RetrainStatus.ABORTED
    assert job.alert_sent_at is not None
    assert len(mail.outbox) == 1
    # Primero la evidencia (AuditEvent), después la notificación.
    aborto = AuditEvent.objects.filter(action="MODEL_RETRAINED", payload__deployment="aborted")
    assert aborto.exists()
