# ADR-006: Allowlist de modelos en el motor de IA

- **Fecha:** 2025 (proyecto) / documentado: 2026-11-26
- **Estado:** Aceptada
- **Alcance:** backend (`backend/apps/ai_engine/`, `backend/apps/model_registry/`)

## Contexto

El motor IA es un sistema híbrido evolutivo: el aprendizaje activo produce
**nuevas versiones** de modelos (retraining) que se registran en
`model_registry` (estados ACTIVE / SHADOW / ARCHIVED). Cualquier mecanismo
que cargue artefactos o proveedores de modelo sin control introduciría
riesgo: ejecutar un artefacto no aprobado, revivir una versión archivada, o
apuntar a un proveedor/pipeline no autorizado. En un proceso con efecto
legal, el modelo que emite puntajes debe ser **exactamente** el aprobado.

## Decisión

El `ai_engine` opera con una **allowlist** estricta:

1. Solo se cargan y ejecutan **versiones registradas** en `model_registry`
   (verificadas por identificador de versión), nunca rutas o artefactos
   libres.
2. Solo los estados permitidos son ejecutables: ACTIVE (y SHADOW para
   comparación controlada; ARCHIVED jamás ejecuta).
3. Los proveedores/backends de cálculo disponibles están enumerados en el
   registry del engine (`apps/ai_engine/registry.py` + `interfaces.py`);
   agregar uno nuevo es un cambio de código revisado, no configuración
   runtime arbitraria.
4. Toda ejecución queda trazada en auditoría con la versión de modelo usada,
   haciendo reproducible cada dictamen asistido.

## Consecuencias

**Positivas**
- Reproducibilidad: cada análisis es attributable a una versión exacta de
  modelo (evidencia clave para la tesis y para la operación).
- El despliegue de nuevos modelos es explícito: retraining → validación →
  SHADOW → ACTIVE, con rollback seguro.
- Superficie de ataque reducida (no hay carga de artefactos arbitrarios).

**Negativas / costos**
- El despliegue de un modelo nuevo requiere el flujo completo del registry
  (más fricción deliberada).
- El stub determinista de tests (`ai_engine/stub.py`) se gestiona como un
  proveedor más de la allowlist, claramente marcado para pruebas.

## Alternativas consideradas

- **Configuración runtime libre (rutas/URLs por settings)**: flexible pero
  inauditable; descartada por el requisito legal de trazabilidad.
- **Blacklist de proveedores**: insegura por diseño (siempre existirá un
  proveedor nuevo); la allowlist invierte el default a "nada corre salvo lo
  aprobado".
