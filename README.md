# OCPI · Marcas Tesis — Sistema de Examen Sustantivo de Marcas Asistido por IA

Monorepo del Trabajo de Grado (TFG) de Ingeniería Informática:

> **"Modelo de Inteligencia Artificial con Aprendizaje Activo para Automatizar
> el Examen de las Marcas en la Oficina Cubana de la Propiedad Industrial
> (OCPI)"**

El sistema asiste al examen sustantivo de marcas con un motor híbrido de IA
(similaridad **visual CNN** + **fonética** + **semántica** + **clasificación
Niza**), aprendizaje activo a partir del *feedback* del examinador y un bucle
**human-in-the-loop**: la IA propone, el examinador decide y el sistema
aprende. El backend Django/DRF expone un contrato **OpenAPI 3.1** en `/api/v1`;
el frontend Next.js/React 19 consume ese contrato mediante un *adapter*
(`MockApiClient` / `HttpApiClient`).

| Rol | Persona / Institución |
|---|---|
| Autor | **Julio Cesar Drake González** |
| Tutor | [Nombre del tutor] — [Tutor principal] |
| Institución | Universidad Tecnológica de La Habana **"José Antonio Echeverría" (CUJAE)**, Filial de Ciencias Técnicas Diez de Octubre |
| Entidad colaboradora | Oficina Cubana de la Propiedad Industrial (**OCPI**) |
| Versión actual | `1.10.0` (ver [`CHANGELOG.md`](CHANGELOG.md) y [`VERSION`](VERSION)) |

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Django 5.2 + DRF 3.16 · PostgreSQL 16 · Celery + Redis · OpenAPI 3.1 (drf-spectacular) |
| IA | Motor híbrido (CNN visual + fonético + semántico + Niza) · registro de versiones (`model_registry`) · aprendizaje activo (`feedback`) |
| Frontend | Next.js 16 (App Router) + React 19 + TypeScript strict · Tailwind 4 + shadcn/ui · TanStack Query v5 · Zustand · RHF+Zod · Recharts |
| Calidad | pytest (259 tests, cobertura 85.3%) · schemathesis · Vitest + RTL + jest-axe · ruff/black/mypy · ESLint/TypeScript strict |
| Infra | Docker Compose (backend + PostgreSQL + Redis + nginx) · GitHub Actions (CI/CD/CodeQL) |

## Estructura del monorepo

```
ocpi-marcas-tesis/
├── backend/    # API Django/DRF + motor IA + contrato OpenAPI (ver backend/README.md)
├── frontend/   # SPA Next.js + React (ver frontend/README.md)
├── docs/       # Tesis, benchmark empírico, defensa, ADRs, manuales (ver docs/README.md)
├── scripts/    # Empaquetado reproducible y verificación del repo
└── .github/    # Workflows CI/CD, plantillas de issues/PR, dependabot
```

Detalle completo con propósito de cada carpeta: [`REPO_STRUCTURE.md`](REPO_STRUCTURE.md).

## Quickstart

```bash
# 1. Clonar e instalar dependencias (backend: uv; frontend: bun)
git clone https://github.com/USUARIO-PLACEHOLDER/ocpi-marcas-tesis.git
cd ocpi-marcas-tesis && make install

# 2. Configurar entornos (nunca se commitean .env reales)
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

# 3. Levantar infraestructura y desarrollo
make docker-up        # PostgreSQL 16 + Redis + API en :8000
cd frontend && bun run dev   # SPA en :3000 (NEXT_PUBLIC_USE_MOCKS=false para API real)
```

Instalación end-to-end detallada (incluye Windows/WSL2, tests, verificación
E2E y troubleshooting): [`INSTALL.md`](INSTALL.md).

## Documentación

| Qué | Dónde |
|---|---|
| Mapa completo de la documentación | [`docs/README.md`](docs/README.md) |
| Tesis (mapeo del documento Word PP3 a capítulos) | [`docs/tesis/README.md`](docs/tesis/README.md) |
| Benchmark empírico con examinadores | [`docs/benchmark/README.md`](docs/benchmark/README.md) |
| Decisiones de arquitectura (ADRs) | [`docs/decisiones-arquitectura/`](docs/decisiones-arquitectura/README.md) |
| Manual técnico del motor IA | [`backend/docs/REAL_AI_ENGINE.md`](backend/docs/REAL_AI_ENGINE.md) |
| Despliegue | [`backend/docs/DEPLOYMENT.md`](backend/docs/DEPLOYMENT.md) e [`INSTALL.md`](INSTALL.md) |
| Defensa (guion, preguntas del tribunal) | [`docs/defensa/`](docs/defensa/README.md) |

## Calidad y CI

- Backend: `pytest` sobre **PostgreSQL 16 real** (carril SQLite opcional de
  portabilidad), cobertura ≥ 85%, validación del esquema con
  `drf-spectacular --validate` y fuzzing de contrato con **schemathesis**.
- Frontend: Vitest + RTL + jest-axe (accesibilidad), cobertura ≥ 70% en las
  carpetas de dominio (`vitest.config.ts`).
- Contrato: `backend/scripts/check_ts_contract.sh` garantiza que los tipos TS
  generados coincidan con `openapi.yaml`.
- GitHub Actions: `ci-backend.yml`, `ci-frontend.yml`, `ci-contract.yml`,
  `release.yml` (empaqueta y publica el `.zip` con SHA-256), `codeql.yml`
  (análisis semanal de seguridad).

## Empaquetado del entregable

```bash
bash scripts/verify_repo.sh        # valida que el repo esté completo (exit 0 = listo)
bash scripts/package_project.sh    # genera dist/OCPI-Marcas-Tesis-v{VERSION}-{fecha}.zip + SHA-256
python scripts/package_project.py  # equivalente cross-platform (Windows)
```

## Evaluación y defensa

Material de la defensa oppone en [`docs/defensa/`](docs/defensa/README.md)
(guion con tiempos, banco de preguntas del tribunal, carpeta de diapositivas).
Los resultados empíricos del benchmark con examinadores de la OCPI se
documentan en [`docs/benchmark/`](docs/benchmark/README.md) y en el capítulo
de resultados ([`docs/tesis/capitulos/05-resultados.md`](docs/tesis/capitulos/05-resultados.md)).

## Licencia

[MIT](LICENSE) — con **nota institucional**: la reutilización productiva puede
requerir autorización de la OCPI; los datos reales de expedientes **no** se
incluyen en este repositorio.

## Cómo citar

Ver [`CITATION.cff`](CITATION.cff) (formato Citation File Framework 1.2.0).

```bibtex
@misc{drake2026ocpi,
  author       = {Drake Gonz{\'a}lez, Julio Cesar},
  title        = {Modelo de Inteligencia Artificial con Aprendizaje Activo
                  para Automatizar el Examen de las Marcas en la OCPI},
  institution  = {Universidad Tecnol{\'o}gica de La Habana (CUJAE)},
  year         = {2026},
  note         = {Trabajo de Grado, versi{\'o}n 1.10.0}
}
```

## Contacto

- Autor: `[email del autor]` (placeholder — completar antes de publicar)
- Reporte de vulnerabilidades: [`SECURITY.md`](SECURITY.md) (no abrir issues públicas)
