"""Serializers de glossary (claves camelCase exactas del contrato)."""

from rest_framework import serializers


class NizaGlossaryItemSerializer(serializers.Serializer):
    """Contrato `NizaGlossaryItem`: término, clase, descripción y sinónimos."""

    term = serializers.CharField()
    nizaClass = serializers.IntegerField(source="niza_class")
    classDescription = serializers.CharField(source="class_description")
    synonyms = serializers.JSONField()
