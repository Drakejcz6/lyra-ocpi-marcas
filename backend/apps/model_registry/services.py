"""Servicios del registro de versiones: activación y rollback con reglas de negocio.

Regla 4 (guard de F1): no se permite desplegar una versión cuyo F1 degrade más
de 5% respecto de la versión activa, salvo que sea un rollback explícito del
ADMIN (el rollback siempre restaura la versión elegida; el guard solo aplica
cuando la versión a activar es MÁS NUEVA que la activa).

Concurrencia (hallazgo rollback simultáneo): el rollback corre en transacción
atómica con `select_for_update` sobre la versión objetivo y sobre la ACTIVA
(bloqueo pesimista de fila + re-chequeo bajo lock). Dos admins simultáneos se
serializan: el segundo ve el nuevo estado y aborta con 409 ALREADY_ACTIVE, y la
restricción parcial `unique_active_model_version` impide dos ACTIVE en BD.
"""

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.audit.services import AuditAction, record_audit_event
from apps.common.exceptions import ApiError, business_conflict
from apps.model_registry.models import ModelVersion, VersionStatus

if TYPE_CHECKING:  # pragma: no cover
    from rest_framework.request import Request

    from apps.accounts.models import User

F1_DEGRADATION_FACTOR = 0.95  # umbral: >=95% del F1 activo


def get_active_version() -> ModelVersion | None:
    """Devuelve la versión ACTIVE actual o None si aún no hay ninguna."""
    return ModelVersion.objects.filter(status=VersionStatus.ACTIVE).first()


@transaction.atomic
def activate_version(new_version: ModelVersion, *, demote_note: str) -> ModelVersion:
    """Activa `new_version` archivando la activa; audita el cambio de versión.

    Adquiere el lock de fila de la versión ACTIVE (si existe) para que
    activaciones/rollbacks simultáneos se serialicen en la transición.
    """
    active = ModelVersion.objects.select_for_update().filter(status=VersionStatus.ACTIVE).first()
    if active is not None and active.pk == new_version.pk:
        return new_version
    from_version: str | None = None
    if active is not None:
        from_version = active.version
        active.status = VersionStatus.ARCHIVED
        active.rollback_reason = demote_note
        active.save(update_fields=["status", "rollback_reason", "updated_at"])
    new_version.status = VersionStatus.ACTIVE
    new_version.save(update_fields=["status", "updated_at"])
    record_audit_event(
        action=AuditAction.MODEL_ACTIVATED,
        resource_type="model_version",
        resource_id=str(new_version.pk),
        actor=None,
        target=new_version.version,
        payload={"from": from_version, "to": new_version.version},
    )
    return new_version


def rollback_to_version(version_id: str, user: "User", request: "Request") -> ModelVersion:
    """Rollback manual del ADMIN a una versión previa; devuelve la versión activada.

    Lanza ApiError NOT_FOUND si la versión no existe y business_conflict si ya
    está activa (ALREADY_ACTIVE, también ante dos rollbacks simultáneos a la
    misma versión) o si el despliegue viola el guard de degradación de F1
    (Regla 4). Todo el ciclo corre bajo `select_for_update`.
    """
    try:
        with transaction.atomic():
            # Lock pesimista sobre el objetivo y luego sobre la ACTIVE: el
            # orden fijo (objetivo -> activa) evita deadlocks entre admins.
            version = ModelVersion.objects.select_for_update().get(pk=version_id)
            active = (
                ModelVersion.objects.select_for_update().filter(status=VersionStatus.ACTIVE).first()
            )
            if active is not None and active.pk == version.pk:
                raise business_conflict("La versión ya está activa.", "ALREADY_ACTIVE")
            # Regla 4: un despliegue de una versión MÁS NUEVA con F1 degradado
            # >5% se aborta (re-chequeado bajo lock con el estado consistente).
            if (
                active is not None
                and version.trained_at > active.trained_at
                and float(version.metrics.get("f1", 0))
                < float(active.metrics.get("f1", 0)) * F1_DEGRADATION_FACTOR
            ):
                raise business_conflict(
                    (
                        f"Despliegue abortado: la versión {version.version} reduce el F1 "
                        f"más de 5% respecto a {active.version}."
                    ),
                    "F1_DEGRADATION",
                )
            demote_note = f"Revertido a {version.version} por {user.username}"
            result = activate_version(version, demote_note=demote_note)
            record_audit_event(
                action=AuditAction.MODEL_ROLLBACK,
                resource_type="model_version",
                resource_id=str(version.pk),
                actor=user,
                target=version.version,
                payload={"from": active.version if active else None, "to": version.version},
                request=request,
            )
            return result
    except ModelVersion.DoesNotExist:
        raise ApiError(
            code="NOT_FOUND", message="Versión del modelo no encontrada.", status_code=404
        ) from None
    except (ValueError, TypeError, ValidationError):
        # PK con formato inválido (no es UUID): 404 del contrato, no 500.
        raise ApiError(
            code="NOT_FOUND", message="Versión del modelo no encontrada.", status_code=404
        ) from None
    except IntegrityError as exc:
        # Backstop de BD: dos ACTIVE simultáneos violan unique_active_model_version.
        if "unique_active_model_version" not in str(exc).lower():
            raise
        raise business_conflict(
            "Otro cambio de versión está en curso; reintente en unos segundos.",
            "ROLLBACK_IN_PROGRESS",
        ) from None
