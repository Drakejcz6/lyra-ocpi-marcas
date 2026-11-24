"""Servicios de auditoría: registro encadenado y verificación de integridad."""

import hashlib
import json
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.common.middleware import get_client_ip, get_current_request, get_user_agent


class AuditAction:
    """Catálogo de acciones (enum `AuditAction` del frontend)."""

    LOGIN = "LOGIN"
    ANALYSIS_STARTED = "ANALYSIS_STARTED"
    ANALYSIS_COMPLETED = "ANALYSIS_COMPLETED"
    DRAFT_GENERATED = "DRAFT_GENERATED"
    DRAFT_EDITED = "DRAFT_EDITED"
    FEEDBACK_ACCEPTED = "FEEDBACK_ACCEPTED"
    FEEDBACK_CORRECTED = "FEEDBACK_CORRECTED"
    FEEDBACK_REJECTED = "FEEDBACK_REJECTED"
    DECISION_SUBMITTED = "DECISION_SUBMITTED"
    MODEL_RETRAINED = "MODEL_RETRAINED"
    MODEL_ACTIVATED = "MODEL_ACTIVATED"
    MODEL_ROLLBACK = "MODEL_ROLLBACK"
    USER_CREATED = "USER_CREATED"
    USER_UPDATED = "USER_UPDATED"
    USER_DELETED = "USER_DELETED"
    BATCH_UPLOADED = "BATCH_UPLOADED"


def compute_hash(prev_hash: str, data: dict) -> str:
    """SHA-256 del JSON canónico (claves ordenadas) encadenando el hash previo."""
    canonical = json.dumps(
        {"prev": prev_hash, **data},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _chain_data(event_like: dict) -> dict:
    """Datos canónicos que participan en el hash de un evento."""
    return {
        "action": event_like["action"],
        "actor": event_like["actor"],
        "payload": event_like["payload"],
        "resource_id": str(event_like["resource_id"]),
        "resource_type": event_like["resource_type"],
        "target": event_like["target"],
        "timestamp": event_like["timestamp"],
    }


@transaction.atomic
def record_audit_event(
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    actor: Any = None,
    target: str = "",
    payload: dict | None = None,
    request: Any = None,
) -> AuditEvent:
    """Registra un evento encadenado al último, dentro de una transacción.

    Idempotente respecto al orden: usa SELECT ... FOR UPDATE sobre el último
    evento para serializar inserciones concurrentes (PostgreSQL).
    """
    request = request or get_current_request()
    ip = get_client_ip(request) if request is not None else None
    user_agent = get_user_agent(request) if request is not None else ""

    last = AuditEvent.objects.select_for_update().order_by("-pk").first()
    prev_hash = last.hash_chain if last else ""
    timestamp = timezone.now()
    data = _chain_data(
        {
            "action": action,
            "actor": actor.username if actor else "sistema",
            "payload": payload or {},
            "resource_id": str(resource_id),
            "resource_type": resource_type,
            "target": target,
            "timestamp": timestamp.isoformat(),
        }
    )
    return AuditEvent.objects.create(
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        target=target,
        payload=payload or {},
        ip_address=ip,
        user_agent=user_agent,
        timestamp=timestamp,
        prev_hash=prev_hash,
        hash_chain=compute_hash(prev_hash, data),
    )


def verify_chain() -> tuple[bool, int, int | None]:
    """Recalcula toda la cadena; devuelve (válida, total, primer_pk_corrupto)."""
    prev_hash = ""
    total = 0
    first_broken: int | None = None
    for event in AuditEvent.objects.order_by("pk").iterator():
        total += 1
        data = _chain_data(
            {
                "action": event.action,
                "actor": event.actor.username if event.actor else "sistema",
                "payload": event.payload,
                "resource_id": event.resource_id,
                "resource_type": event.resource_type,
                "target": event.target,
                "timestamp": event.timestamp.isoformat(),
            }
        )
        expected = compute_hash(prev_hash, data)
        if (event.prev_hash != prev_hash or event.hash_chain != expected) and first_broken is None:
            first_broken = event.pk
        prev_hash = event.hash_chain
    return (first_broken is None, total, first_broken)
