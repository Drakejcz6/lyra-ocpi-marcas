# CONTRIBUTING.md — Guía de contribución

Gracias por contribuir al monorepo **OCPI · Marcas Tesis**. Este documento
describe el flujo esperado de cambios y los estándares de calidad que la CI
hace cumplir.

> **Nota:** durante el ciclo de tesis, el flujo principal es
> `rama del alumno → revisión del tutor → merge a main`. Tras la defensa, se
> aplican las mismas reglas para contribuciones externas.

## 1. Flujo de trabajo

1. Abre un **issue** (plantillas: bug, feature, question, thesis_feedback)
   describiendo el problema o la mejora.
2. Crea una rama desde `main`:
   - `feat/<área>-<resumen>` — funcionalidad nueva (`feat/exams-export-pdf`)
   - `fix/<área>-<resumen>` — corrección (`fix/dashboard-cache-ttl`)
   - `docs/<tema>` — documentación (`docs/benchmark-protocol`)
   - `chore/<tema>` — tooling/CI (`chore/dependabot`)
3. Desarrolla con tests y docs al día (ver §4).
4. Abre un **Pull Request** con la plantilla (`.github/PULL_REQUEST_TEMPLATE.md`).
5. El review verifica: tests verdes, contrato sincronizado, CHANGELOG
   actualizado, sin secretos.

## 2. Conventional Commits

Los mensajes siguen [Conventional Commits 1.0.0](https://www.conventionalcommits.org/):

```
<tipo>(<área>)!: <resumen en imperativo, ≤ 72 caracteres>

[cuerpo opcional]

[footer opcional: Closes #123, BREAKING CHANGE: ...]
```

Tipos: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`,
`ci`, `chore`, `revert`. El `!` indica ruptura de contrato (requiere bump de
versión mayor en `backend/openapi.yaml`).

Ejemplos reales del proyecto:

```
feat(exams): agrega pestaña de auditoría al detalle del examen
fix(common): corrige rotación de clave PII con prefijo v1 huérfano
ci(backend): añade carril SQLite de portabilidad al pipeline
docs(benchmark): actualiza rutas del script tras mover a scripts/
```

## 3. Estándares de código

### Backend (`backend/`)

| Herramienta | Alcance | Comando local |
|---|---|---|
| `ruff` | lint (obligatorio en CI) | `cd backend && uv run ruff check .` |
| `black` | formato (verificado en CI) | `cd backend && uv run black --check .` |
| `mypy` | tipos (baseline con deuda declarada; no bloqueante) | `cd backend && uv run mypy .` |
| `pytest` | 259 tests, PostgreSQL 16 real, cobertura ≥ 80% | ver §4 |

Convenciones: serializers/views/services/selectors separados por app;
contrato OpenAPI como fuente de verdad (`openapi.yaml` → `make contract`);
errores con envelope `{code, message, details?}`; paginación
`{count, next, previous, results}`.

### Frontend (`frontend/`)

| Herramienta | Alcance | Comando local |
|---|---|---|
| `eslint` | lint (obligatorio) | `cd frontend && bun run lint` |
| `tsc --noEmit` | tipos strict (sin `any`) | `cd frontend && bunx tsc --noEmit` |
| `vitest` | tests + cobertura ≥ 70% en dominio | ver §4 |

Convenciones: arquitectura feature-based (`src/features/...`), Adapter de API
(`src/shared/api/index.ts` — `MockApiClient`/`HttpApiClient` según
`NEXT_PUBLIC_USE_MOCKS`), TanStack Query para estado servidor, Zustand para
auth/UI, RHF+Zod en formularios, tokens solo en memoria.

## 4. Tests locales antes de abrir un PR

```bash
# Backend (PostgreSQL 16 local via docker compose, o SQLite de portabilidad)
cd backend
uv sync --extra dev
TEST_DATABASE_URL="postgres://ocpi:ocpi@localhost:5432/ocpi" uv run pytest -q -m "not slow"
OCPI_TEST_SQLITE=1 uv run pytest -q -m "not slow"     # carril rápido opcional

# Contrato (OpenAPI ↔ TypeScript)
cd backend && sh scripts/check_ts_contract.sh          # en monorepo: FRONTEND_DIR=../frontend

# Fuzzing de contrato (levanta servidor real y hace schemathesis)
cd backend && sh scripts/run_schemathesis.sh

# Frontend
cd frontend
bun install
bun run lint
bunx tsc --noEmit
bun run test              # vitest run
bun run test:coverage     # con umbrales de cobertura del dominio
```

## 5. CHANGELOG y versiones

- Todo cambio visible actualiza el CHANGELOG del subproyecto correspondiente
  (`backend/CHANGELOG.md`, `frontend/CHANGELOG.md`) y, si cambia la versión
  de entrega, `VERSION` raíz + `CITATION.cff` (+ `APP_VERSION` del entorno y
  `openapi.yaml#info.version` SOLO si cambia la versión del CONTRATO, según
  la convención de `backend/CHANGELOG.md` y el meta-test
  `test_openapi_sync.py`).
- Formato Keep a Changelog: `Añadido / Cambiado / Corregido / Eliminado /
  Seguridad`, entradas datadas (ISO-8601).

## 6. Seguridad y datos

- **Nunca** commitear `.env`, claves, tokens, ni datos reales de expedientes
  de la OCPI. Ver `SECURITY.md` y `docs/benchmark/datos/README.md`.
- Los PDFs de prueba (`backend/media_test/`) son sintéticos/anonimizados.

## 7. ¿Dudas?

Abre un issue con la plantilla `question.md` o escribe al correo de contacto
de `SECURITY.md`.
