# APPS_AUDIT_DB_COMPAT.md — Auditoría de compatibilidad SQLite vs PostgreSQL 16

**Hallazgo 4 de revisión senior — backend OCPI.**
Fecha: 2026-11-25 · Alcance: los 17 apps del monolito (`apps/`) · Versión de
referencia de producción: PostgreSQL 16 (`postgres:16-alpine` en
`docker-compose.yml`).

## 1. Objetivo y método

Resolver la contradicción "SQLite solo para pruebas" vs "PostgreSQL en
producción" sin que los tests validen un comportamiento que no se replica en
producción. Método (PASO 1, solo lectura — sin cambiar código):

1. Inspección completa de los `models.py`, `migrations/` y `Meta` de las 17
   apps (14 con modelos; `ai_engine`, `dashboard` y `common` no definen
   tablas propias — `common` solo abstractos).
2. Búsqueda sistemática de features no portables a SQLite con los patrones:
   `ArrayField`, `HStoreField`, `RangeField`, `GinIndex|GistIndex|BrinIndex|
   BTreeIndex|HashIndex|SpGistIndex`, `django.contrib.postgres`, operadores
   PostgreSQL (`@>`, `&&`), lookups divergentes (`__contains`/`__contained_by`
   /`__has_key*`/`__overlap` sobre JSONField), `RawSQL`/`raw(`/`cursor()`,
   `unaccent`, funciones `postgres.*` y `ExpressionWrapper`/`Func`.
3. Revisión de SQL crudo y de dependencias del vendor en
   `services.py`/`selectors.py`/`tasks.py`/`conftest.py`.

## 2. Resumen ejecutivo

| Métrica | Resultado |
|---|---|
| `ArrayField` / `HStoreField` / `RangeField` | **0 usos** |
| Índices PostgreSQL (`GinIndex`, `GistIndex`, ...) | **0 usos** (solo `models.Index` estándar) |
| `django.contrib.postgres` (cualquier módulo) | **0 imports** |
| Constraints con operadores PostgreSQL (`@>`, `&&`) | **0 usos** |
| Consultas ORM sobre claves JSON (`jsonb containment` etc.) | **0 usos** (JSONField solo almacenamiento) |
| `RawSQL` / `.raw()` / `unaccent` / funciones `postgres.*` | **0 usos** |
| `connection.cursor()` SQL crudo | 3 archivos, **todos vendor-guarded** (capa auditoría, hallazgo 3) |
| `JSONField` (portable, `django.db.models`) | **16 columnas** en 12 modelos |
| Partial `UniqueConstraint` (condicionadas) | 2 (portables: SQLite admite índices parciales) |
| `CheckConstraint` con `Length` transform | 1 (portable: `LENGTH()`/`length()` existen en ambos) |
| `select_for_update()` | 5 usos — **no-op en SQLite, locks de fila en PG** (divergencia clave) |

**Conclusión del informe:** el esquema de datos NO contiene ninguna feature
PostgreSQL-específica — el "ArrayField en SQLite implícito" que este hallazgo
anticipaba (`clases_niza`, `codigos_viena`, `sinonimos` como arrays) **no
existe**: esas piezas se modelaron portables desde el origen (`niza_class`
entero + tabla `ExamProduct`; `ReferenceTrademark.niza_class` entero;
`glossary.synonyms` JSONField). Las divergencias reales están en el
**comportamiento de ejecución** (locks de fila, triggers, collation), no en el
esquema — y se cierran ejecutando la suite contra PostgreSQL real (PASO 2/3,
§5).

## 3. Inventario por app

Convención: "SQLite ✓" = soportado nativamente por SQLite 3 con el backend
Django `sqlite3`; "PG ✓" = se beneficia de PostgreSQL. Impacto = riesgo de
que un test en SQLite valide algo distinto a producción.

| App | Modelo | Campo / feature | SQLite | Impacto en consultabilidad e indexación |
|---|---|---|---|---|
| accounts | `User` | UUID pk, `role` (db_index), email unique | ✓ | Nulo. Collation de `unique` difiere solo en acentos (residual, §6) |
| audit | `AuditEvent` | `payload` JSONField; pk entera secuencial; `hash_chain`; FK actor `PROTECT` | ✓ | Nulo en esquema. **Triggers append-only** (migr. `0002`): solo PG — hoy corren en la suite PG (hallazgo 4) |
| ai_engine | — | sin modelos (ABC + stub) | — | Nulo |
| exams | `Applicant`, `Representative` | `AESGCMEncryptedField` (CharField, cifrado a nivel app) | ✓ | Vendor-agnóstico: el cifrado es Python, no BD |
| exams | `Exam` | `CheckConstraint` rango `ai_confidence` (Q); `db_index` status; ImageField | ✓ | CHECK portable en ambos vendors |
| exams | `ExamProduct`, `ExamStatusEvent` | FK + índices simples | ✓ | Nulo. `products` como FILAS (no array): consultable/indexable en ambos |
| trademarks | `ReferenceTrademark` | `Index(niza_class, source)` compuesto | ✓ | Nulo (B-tree estándar) |
| interference | `Interference` | `similarity_types` JSONField (lista) | ✓ | Solo lectura serializada; **sin** filtros por elementos (✓ guarda de portabilidad) |
| niza | `NizaValidation` | `items` JSONField (lista de dicts) | ✓ | Idem: blob de resultados IA |
| distinctiveness | `DistinctivenessResult` | `suggestions` JSONField | ✓ | Idem |
| documents | `PowerValidation` | `fields`/`issues`/`bounding_boxes` JSONField ×3; FileField | ✓ | Idem. `has_error`/`is_valid` se evalúan en Python (portable por diseño) |
| dictamen | `DraftDictamen` | `legal_basis` JSONField; FileField PDF | ✓ | Idem |
| decisions | `Decision` | JSONField ×3; `CheckConstraint` con `justification__length__gte=20`; `UniqueConstraint(exam)` | ✓ | `Length` transform portable (PG `length()`, SQLite `LENGTH()`); CHECK falla igual en ambos (test de paridad incluido) |
| feedback | `Feedback` | JSONField ×2 (snapshots); `db_index` | ✓ | Nulo |
| admin_ops | `RetrainJob` | **Partial UniqueConstraint** (`status=RUNNING`) | ✓ | Portable: SQLite soporta índices parciales con WHERE |
| model_registry | `ModelVersion` | `metrics` JSONField; **Partial UniqueConstraint** (`status=ACTIVE`) | ✓ | Idem anterior |
| batch | `BatchJob` | `results` JSONField (lista BatchItem) | ✓ | Progreso atómico por ítem en Python; sin filtros JSON |
| glossary | `NizaGlossaryItem` | `synonyms` JSONField; `search_text` denormalizado (`fold_text`) | ✓ | **Mitigación de collation**: búsqueda icontains sobre texto ya plegado → independiente del vendor |
| common | (abstractos) | `UUIDModel`, `TimeStampedModel` | ✓ | UUID pk: UUID en PG, char(32) en SQLite — solo formato de almacenamiento, sin consultas específicas |
| dashboard | — | sin modelos (selectores de agregación sobre `exams`) | ✓ | SQL generado por ORM (Avg/Count/Subquery/ExpressionWrapper): portable |

### 3.1 SQL crudo y dependencias del vendor (inventario completo)

| Archivo | Uso | Guard |
|---|---|---|
| `apps/audit/services.py::missing_audit_triggers` | `information_schema.triggers` | `if connection.vendor != "postgresql": return None` |
| `apps/audit/migrations/0002_audit_append_only.py` | DDL plpgsql (función + 2 triggers) | `schema_editor.connection.vendor == "postgresql"` (no-op en SQLite) |
| `apps/audit/tests/test_audit_chain.py::_tamper_directly` | `SET LOCAL session_replication_role = 'replica'` | solo PG; modela al atacante superusuario contra la capa 1 |
| `apps/audit/tests/test_audit_append_only.py` | introspección + DROP TRIGGER (simula manipulación) | `@pytest.mark.postgres_only` |
| `apps/exams/tests/factories.py`, `seed_demo` | `bulk_create` con `batch_size` | portable (batch_size respetado por ambos backends) |

### 3.2 Divergencias de ejecución (no de esquema) detectadas

| Divergencia | SQLite (carril rápido) | PostgreSQL (producción) | Tratamiento |
|---|---|---|---|
| `select_for_update()` | no-op (silencioso) | lock de fila real | Los tests de concurrencia (hallazgo 2) validan INVARIANTES (unique + IntegrityError + idempotencia), no locks; **desde el hallazgo 4 también corren sobre PG real en cada push** |
| Triggers append-only | no aplican (no-op de migración) | activos | Tests `postgres_only` corren en la suite PG por defecto |
| Collation `icontains`/`ORDER BY` | LIKE plega solo ASCII | ILIKE según locale | Glosario: `fold_text` (portable). Resto de búsquedas: términos ASCII en práctica (expedientes/usernames) — residual declarado |
| `max_length` de CharField | no impuesto por la BD | `varchar(n)` impone | Los serializadores DRF ya validan `max_length`; sin campos en riesgo (cifrado AESGCM: 512 chars ≫ ciphertext real) |
| `GenericIPAddressField` | varchar | tipo `inet` (valida formato en BD) | DRF ya valida IP o null; sin inputs inválidos en flujo |
| Secuencias `AutoField` (audit pk) | sin huecos | huecos por rollback (las secuencias no retroceden) | La cadena encadena por `ORDER BY pk` con `select_for_update` sobre el último evento: los huecos no la afectan (verificado en PG) |

## 4. Decisión (PASO 2) — Opción A con carril SQLite explícito

El criterio del hallazgo: Opción A si ≥3 usos críticos de features PG;
Opción B si ≤2 y sustituibles. **El informe certifica 0 usos de features no
portables en el esquema**, de modo que la migración de campos que prescribe
la Opción B (ArrayField → JSONField) es **vacía** — no hay nada que migrar
(declaración explícita: el preámbulo anticipaba ArrayFields que el código
real nunca tuvo). Pero el riesgo que motivó el hallazgo está en la dirección
opuesta: SQLite valida MENOS que producción (no-op de `select_for_update`,
sin triggers, collation distinta). Por eso:

**Se adopta la Opción A: PostgreSQL 16 real como plataforma de pruebas
autoritativa**, manteniendo SQLite como carril rápido explícito (el "test
rápido + PG" que el PASO 4 admite, pero con PG en cada push, no solo nightly).

1. `pytest` a secas = **PostgreSQL 16 real** (pgserver embebido; sin docker):
   los triggers del hallazgo 3, los locks del hallazgo 2 y las CHECK
   constraints se validan en cada corrida.
2. `TEST_DATABASE_URL=...` = PostgreSQL externa (CI con service container
   `postgres:16`, intranet).
3. `OCPI_TEST_SQLITE=1` = carril SQLite rápido: las guardas de portabilidad
   (`test_db_portability.py`) siguen aplicando y los tests vendor-específicos
   se saltan con justificación.
4. CI: job `backend-test-postgres` (autoritativo, con service container PG 16
   y gate de cobertura ≥80%) + `backend-test-sqlite` (rápido) +
   `backend-lint`. No se necesita job nightly: PG se valida en cada push.

### 4.1 Consolidación de infraestructura (elimina duplicación del hallazgo 3)

- `config/settings/pgtest.py` y `scripts/pgtest_server.py` **se eliminan**:
  su función (arrancar PG e inyectar la URI) pasa a `config/__init__.py`,
  que se ejecuta siempre antes que `config.settings.*` (semántica de
  import de paquetes). Un único settings (`test.py`) y un único comando
  (`pytest`) para todos los carriles.
- La resolución evita efectos colaterales fuera de pytest (`"pytest" in
  sys.modules`): mypy/django-stubs y manage.py cargan settings sin arrancar
  PostgreSQL.

## 5. Evidencia empírica (PASO 3)

Ejecutadas en el entorno de desarrollo (pgserver embebido, PG 16.x local):

| Carril | Comando | Resultado | Tiempo |
|---|---|---|---|
| PostgreSQL real (autoritativo) | `pytest -q` (pgserver embebido) | **185 passed** (los 5 `postgres_only` + las 6 guardas incluidos) | 24.6 s |
| SQLite (rápido) | `OCPI_TEST_SQLITE=1 pytest -q` | 179 passed, 6 skipped (5 `postgres_only` + 1 guarda de vendor, justificados) | 28.9 s |

- **Tiempo de arranque de PostgreSQL embebida (pgserver, pgdata en `/tmp/ocpi-pgtest`)**:
  reutilización en caliente **0.20 s** (medido), arranque con pgdata existente
  < 3 s; descarga de binarios solo la primera vez (~1 min). **Coste total
  frente a SQLite: < 1 s** — perfectamente aceptable para CI y para el ciclo
  local; muy por debajo del rango 10-15 s que el hallazgo estimaba para
  testcontainers.
- El test `@pytest.mark.slow` (`dashboard_performance_200k`) corre en local
  sobre PG embebida (**1 passed en 17.5 s**, medido, incluye las 200 000
  inserciones sobre PostgreSQL); CI lo excluye (`-m "not slow"`) por
  estabilidad de tiempos en runners compartidos, igual que antes.
- Los tests de rendimiento con GinIndex que prescribe la Opción B (50k en
  <200 ms) **no aplican**: no existe ningún ArrayField que migrar ni consulta
  JSON que indexar (§2 y §3) — la guard `test_no_divergent_json_or_array_lookups_in_source`
  asegura que ese estado se mantenga. El requisito de rendimiento de
  consultas queda cubierto por `dashboard_performance_200k` (920 ms en 200k).

## 6. Divergencias residuales declaradas (aceptadas con justificación)

1. **Collation** (`ORDER BY`, `unique` sobre texto con acentos): SQLite plega
   solo ASCII. Riesgo actual nulo (búsquedas sobre texto plegado
   (`fold_text`) o términos ASCII); cualquier búsqueda futura sensible a
   acentos DEBE denormalizar con `fold_text` (patrón `glossary`).
2. **`select_for_update` en el carril SQLite**: no-op. Los tests de
   concurrencia ya no dependen de él para los invariantes, y la corrida PG
   lo ejercita realmente.
3. **Formato de UUID en disco** (char en SQLite vs uuid en PG): sin lógica
   que lo dependa (el ORM abstruye).

Estas limitaciones están documentadas en README §5.1 y aceptadas porque la
suite PostgreSQL es la autoritativa; el carril SQLite es una optimización de
ciclo, nunca la fuente de verdad.

## 7. Estado de calidad al cerrar el hallazgo

- `ruff check .` y `black --check .`: **limpios** (246 archivos).
- **mypy**: los 3 archivos tocados por este hallazgo (`config/__init__.py`,
  `config/settings/test.py`, `apps/common/tests/test_db_portability.py`)
  están limpios. EL RESTO del repo arrastraba YA (antes del hallazgo 4,
  verificado sobre archivos no tocados) 205 errores de drift del baseline
  con mypy 1.20.2 + django-stubs 5.x (factory_boy/`Meta.indexes`), en 43
  archivos de tests/serializers/models: deuda declarada, fuera de alcance de
  este hallazgo; el gate de CI la ejecuta en modo no bloqueante (`
  continue-on-error`) hasta una pasada dedicada de tipado.
- `python manage.py spectacular --validate`: **exit 0** (contrato intacto;
  nota de entorno: en este sandbox `DATABASE_URL` global del host contiene
  `file://` de Prisma y hay que limpiarla: `env -u DATABASE_URL`).

## 8. Comandos de reproducción

```bash
# Carril autoritativo (PostgreSQL 16 real embebida; sin docker):
pytest -q

# Carril con PostgreSQL externa (docker-compose o intranet):
docker compose up -d db
TEST_DATABASE_URL=postgres://ocpi:ocpi@localhost:5432/ocpi pytest -q

# Carril SQLite rápido (portabilidad):
OCPI_TEST_SQLITE=1 pytest -q

# Solo pruebas vendor-específicas (triggers append-only, hallazgo 3):
pytest -q -m postgres_only

# Guardas de portabilidad (corren en TODOS los carriles):
pytest -q apps/common/tests/test_db_portability.py
```
