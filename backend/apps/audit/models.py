"""Modelo AuditEvent con cadena de hash para inmutabilidad verificable."""

from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    """Evento de auditoría encadenado (regla de negocio 6).

    La clave primaria entera monótona garantiza el orden de la cadena;
    el hash se calcula como SHA-256 de un JSON canónico que incluye el
    hash del evento anterior.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="actor",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    action = models.CharField("acción", max_length=32, db_index=True)
    resource_type = models.CharField("tipo de recurso", max_length=32)
    resource_id = models.CharField("id de recurso", max_length=64, db_index=True)
    target = models.CharField("destino legible", max_length=160, blank=True, default="")
    payload = models.JSONField("payload", default=dict, blank=True)
    ip_address = models.GenericIPAddressField("IP", null=True, blank=True)
    user_agent = models.TextField("user agent", blank=True, default="")
    timestamp = models.DateTimeField("fecha", db_index=True, editable=False)
    prev_hash = models.CharField("hash previo", max_length=64, blank=True, default="")
    hash_chain = models.CharField("hash encadenado", max_length=64)

    class Meta:
        verbose_name = "evento de auditoría"
        verbose_name_plural = "eventos de auditoría"
        ordering = ["-timestamp", "-pk"]
        indexes = [
            models.Index(fields=["resource_type", "resource_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} @ {self.resource_type}:{self.resource_id}"
