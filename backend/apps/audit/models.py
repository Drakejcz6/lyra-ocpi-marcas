"""Modelo AuditEvent: cadena de hash + política append-only en 4 capas.

Defensa en profundidad (hallazgo 3 de revisión senior) — ninguna capa basta
sola, cada una acota el atacante/accidente que la anterior no cubre:

1. `hash_chain` SHA-256 encadenado (`audit/services.py`; verificación con
   `manage.py verify_audit_chain`): detecta CUALQUIER modificación de datos,
   incluso hecha con SQL crudo como superusuario.
2. Guardas ORM (este archivo): `save()` sobre una pk existente y `delete()`
   lanzan `NotImplementedError` ANTES de tocar la base de datos — cubren
   accidentes de código Django (admin, fixtures, código futuro).
3. Triggers PostgreSQL `BEFORE UPDATE/DELETE` (migración
   `0002_audit_append_only`): abortan UPDATE y DELETE a nivel de BD incluso
   viajando por SQL crudo con el rol de la app.
4. Permisos del rol de la app en producción: `REVOKE UPDATE, DELETE ON
   audit_auditevent FROM ocpi_app;` (docs/DEPLOYMENT.md §4.2) — la capa
   definitiva si alguien dropeara los triggers.
"""

from typing import Any

from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    """Evento de auditoría encadenado y append-only (regla de negocio 6).

    La clave primaria entera monótona garantiza el orden de la cadena;
    el hash se calcula como SHA-256 de un JSON canónico que incluye el
    hash del evento anterior. La tabla SOLO admite INSERT y SELECT:

    - `save()` lanza `NotImplementedError` si la instancia ya existe en BD
      (bloquea cualquier UPDATE vía ORM antes de emitir SQL).
    - `delete()` lanza `NotImplementedError` siempre (bloquea el DELETE de
      instancia antes de emitir SQL).
    - UPDATE/DELETE por queryset o SQL crudo quedan bloqueados por los
      triggers de la migración `0002_audit_append_only` (PostgreSQL).
    - El FK `actor` es `on_delete=PROTECT`: un usuario con eventos de
      auditoría no puede eliminarse físicamente (la operación soportada es
      el soft-delete de `accounts.services.deactivate_user`); con `SET_NULL`
      el borrado físico dispararía un UPDATE sobre esta tabla y moriría
      contra el trigger con un error críptico.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="actor",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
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

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Solo INSERT: un evento ya persistido nunca se modifica.

        Se lanza ANTES de tocar la BD, de modo que el error no depende del
        vendor ni de que los triggers existan (capa 2; la capa 3 cubre el
        mismo caso para UPDATEs por queryset o SQL crudo).
        """
        if self.pk is not None:
            raise NotImplementedError(
                "audit_event es append-only: un evento existente no puede "
                "modificarse. Registre un nuevo evento con "
                "apps.audit.services.record_audit_event."
            )
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        """Los eventos de auditoría nunca se eliminan (antes de tocar la BD)."""
        raise NotImplementedError(
            "audit_event es append-only: los eventos de auditoría no se "
            "eliminan ni a nivel de aplicación ni de base de datos."
        )
