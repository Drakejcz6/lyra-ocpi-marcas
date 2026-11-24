"""App de auditoría inmutable: eventos con cadena de hash SHA-256.

Cada acción del examinador, login y operación administrativa genera un
AuditEvent encadenado (hash del evento anterior + payload) verificable con
`python manage.py verify_audit_chain`.
"""
