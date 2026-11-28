"""Serializadores de auditoría (contrato AuditEvent del frontend)."""

import json

from rest_framework import serializers

from apps.audit.models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer):
    """Forma exacta de `AuditEvent`: {id, timestamp, actor, actorRole, action, target, details?}."""

    id = serializers.SerializerMethodField()
    actor = serializers.SerializerMethodField()
    actorRole = serializers.SerializerMethodField()
    details = serializers.SerializerMethodField()

    class Meta:
        model = AuditEvent
        fields = ("id", "timestamp", "actor", "actorRole", "action", "target", "details")

    def get_id(self, obj: AuditEvent) -> str:
        return str(obj.pk)

    def get_actor(self, obj: AuditEvent) -> str:
        return obj.actor.username if obj.actor else "sistema"

    def get_actorRole(self, obj: AuditEvent) -> str:
        return obj.actor.role if obj.actor else "ADMIN"

    def get_details(self, obj: AuditEvent) -> str:
        if not obj.payload:
            return ""
        return json.dumps(obj.payload, ensure_ascii=False)[:500]
