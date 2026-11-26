# DELIVERABLES.md — Checklist de la entrega (TFG OCPI · Marcas Tesis)

Estado: `[x]` completo y verificado · `[~]` avanzado, pendiente de contenido
final · `[ ]` pendiente. Actualizado contra la versión **1.10.0**.

## 1. Código de producción

| Ítem | Estado | Ubicación | Notas |
|---|---|---|---|
| Backend Django/DRF (18 apps) | [x] | `backend/` | settings base/dev/prod/test, Celery, nginx, docker compose |
| Motor IA híbrido (CNN+fonético+semántico+Niza) | [x] | `backend/apps/ai_engine`, `interference`, `niza`, `distinctiveness` | detalles técnicos en `backend/docs/REAL_AI_ENGINE.md` |
| Aprendizaje activo / feedback | [x] | `backend/apps/feedback`, `admin_ops`, `model_registry` | versiones ACTIVE/SHADOW/ARCHIVED con rollback |
| Auditoría append-only en 4 capas | [x] | `backend/apps/audit` | `verify_audit_chain` incluido |
| Contrato OpenAPI 3.1 | [x] | `backend/openapi.yaml` + `openapi.json` | `drf-spectacular --validate` en CI |
| Frontend Next.js/React 19 (feature-based) | [x] | `frontend/src/` | 7 features, adapter Mock/Http, hash router sandbox |
| Seguridad (PII cifrada, throttling, RBAC) | [x] | `backend/apps/common`, `accounts` | comando `rotate_pii_key` |
| Despliegue dockerizado | [x] | `backend/docker-compose.yml`, `Dockerfile`, `nginx/` | `make docker-up` |

## 2. Pruebas y calidad

| Ítem | Estado | Ubicación | Notas |
|---|---|---|---|
| 259 tests backend sobre PostgreSQL 16 real | [x] | `backend/apps/*/tests/` | `pytest -m "not slow"` |
| Cobertura backend 85.3% | [x] | `pytest --cov` | gate ≥ 80% en CI |
| Carril SQLite de portabilidad | [x] | CI `backend-test-sqlite` | `OCPI_TEST_SQLITE=1` |
| Fuzzing de contrato (schemathesis) | [x] | `backend/scripts/run_schemathesis.sh` | reporte JUnit en `reports/` |
| Suite frontend (Vitest + RTL + jest-axe) | [x] | `frontend/src/**/*.test.tsx` | cobertura ≥ 70% en dominio (`vitest.config.ts`) |
| CI/CD en GitHub Actions | [x] | `.github/workflows/` | backend, frontend, contrato, release, CodeQL |

## 3. Documentación de la tesis

| Ítem | Estado | Ubicación | Notas |
|---|---|---|---|
| README/INSTALL/estructura raíz | [x] | raíz | README-paraguas + INSTALL end-to-end |
| Plantillas de capítulos (00-08) | [~] | `docs/tesis/capitulos/` | estructura + TODOs; el alumno pega el contenido del Word PP3 |
| Mapeo Word → Markdown | [x] | `docs/tesis/README.md` | incluye flujo Word → PDF |
| Anexos A-E | [~] | `docs/anexos/` | plantillas con TODOs específicos |
| Bibliografía (BibTeX) | [~] | `docs/bibliografia/referencias.bib` | plantillas de entradas comentadas |
| Figuras y tablas (convención APA) | [x] | `docs/figuras/`, `docs/tablas/` | READMEs con convención de nombres |
| Manuales (usuario, técnico, instalación) | [~] | `docs/manuales/` | plantillas |
| ADRs (6 decisiones) | [x] | `docs/decisiones-arquitectura/` | contexto/decisión/consecuencias |
| **Documento final Word/PDF de la tesis** | [ ] | `docs/tesis/pdf/` (exportar) | fuente en Word del alumno |

## 4. Benchmark empírico

| Ítem | Estado | Ubicación | Notas |
|---|---|---|---|
| Anexo metodológico (pre-registro) | [x] | `docs/benchmark/ANEXO_METODOLOGICO.md` | diseño within-subject, potencia, validez, riesgos |
| Protocolo resumido | [x] | `docs/benchmark/protocolo.md` | versión operativa D1-D5 |
| Consentimiento informado | [x] | `docs/benchmark/consentimiento_informado.md` | + cuestionario de caracterización |
| Guion del examinador | [x] | `docs/benchmark/guion_examinador.md` | instrucciones neutrales + hojas |
| Script de análisis estadístico | [x] | `docs/benchmark/scripts/benchmark_analysis.py` | validado con datos ficticios (evidencia en `resultados_demo/`) |
| Datos ficticios ejecutables | [x] | `docs/benchmark/datos/*_ejemplo.csv` | 36 mediciones + SUS + TLX + gold |
| Plantillas APA del capítulo | [x] | `docs/benchmark/plantillas_capitulo.md` | tablas 1-8 + captions de figuras |
| **Ejecución real con 3 examinadores OCPI** | [ ] | `docs/benchmark/datos/datos_benchmark.csv` | D1-D5 del cronograma |
| **Resultados reales** | [ ] | `docs/benchmark/resultados/` | salida del script Día 4 |

## 5. Defensa

| Ítem | Estado | Ubicación | Notas |
|---|---|---|---|
| Esqueleto del guion | [x] | `docs/defensa/guion-defensa.md` | con tiempos |
| Banco de preguntas del tribunal | [~] | `docs/defensa/preguntas-tribunal.md` | preguntas sembradas; completar respuestas |
| Diapositivas | [ ] | `docs/defensa/diapositivas/` | TODO |

## 6. Empaquetado y gobernanza

| Ítem | Estado | Ubicación | Notas |
|---|---|---|---|
| Scripts de empaquetado (bash + python) | [x] | `scripts/` | idempotentes, con SHA-256 y manifest |
| Verificación de repo | [x] | `scripts/verify_repo.sh` | exit 0 = listo para empaquetar |
| Gobernanza (LICENSE, CITATION, CoC…) | [x] | raíz | ver `REPO_STRUCTURE.md` |
| Publicación GitHub (repo remoto + release) | [ ] | — | `scripts/init_git_and_push.sh` + tag `v1.10.0` |

### Pendientes críticos antes de la entrega física

1. Ejecutar el benchmark con los 3 examinadores (cronograma en
   `docs/benchmark/ANEXO_METODOLOGICO.md` §7) y pegar resultados en
   `docs/tesis/capitulos/05-resultados.md` usando `plantillas_capitulo.md`.
2. Completar el contenido de los capítulos desde el Word PP3.
3. Preparar diapositivas y respuestas del banco del tribunal.
4. Completar placeholders `[email ...]`, `[Nombre del tutor]`,
   `USUARIO-PLACEHOLDER` en README/SECURITY/CITATION/INSTALL/CHANGELOG.
