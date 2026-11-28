"""Constantes de la política append-only de `audit_auditevent` (hallazgo 3).

Módulo deliberadamente mínimo y estable: lo importan tanto la migración
`0002_audit_append_only` como el comando `verify_audit_chain` para que los
nombres de la función y de los triggers tengan UNA sola fuente de verdad.
Solo contiene literales: una migración no debe depender de código que pueda
cambiar o desaparecer con el tiempo.
"""

# Función PL/pgSQL que aborta UPDATE/DELETE (migración 0002_audit_append_only).
APPEND_ONLY_FUNCTION = "prevent_audit_modification"

# Triggers `BEFORE UPDATE` / `BEFORE DELETE` sobre la tabla de auditoría.
NO_UPDATE_TRIGGER = "audit_event_no_update"
NO_DELETE_TRIGGER = "audit_event_no_delete"

APPEND_ONLY_TRIGGERS: tuple[str, ...] = (NO_UPDATE_TRIGGER, NO_DELETE_TRIGGER)
