# CHANGELOG — Monorepo OCPI · Marcas Tesis

Este archivo es el **indice de versiones** del monorepo. No duplica el detalle:
cada subproyecto mantiene su propio CHANGELOG con las entradas completas.

- Backend: [`backend/CHANGELOG.md`](backend/CHANGELOG.md) (la versión de
  release la fija `APP_VERSION` en el entorno; la línea `version:` de
  `backend/openapi.yaml` es snapshot — ver `apps/common/tests/test_openapi_sync.py`)
- Frontend: [`frontend/CHANGELOG.md`](frontend/CHANGELOG.md) (convencion: los
  tipos del contrato se versionan desde `backend/openapi.yaml` y se regeneran
  en `frontend/src/shared/types/generated.ts`)

## Matriz de versiones

| Version monorepo | Backend | Frontend | Fecha | Notas |
|------------------|---------|----------|-------|-------|
| 1.10.0 | 1.10.0 | 1.2.1 | 2026-11-26 | Version actual. Backend: cierre de hallazgos P2 backend-frontend. Frontend: suite de tests (Vitest + RTL) y anexo metodologico del benchmark. |

## Registro de cambios del envoltorio (meta-monorepo)

Cambios que afectan al envoltorio (gobernanza, docs, CI, empaquetado) y no a
los subproyectos. Se anotan contra la version vigente del monorepo.

## [1.10.0] — 2026-11-26

### Anadido
- Estructura raiz del monorepo: `REPO_STRUCTURE.md`, `Makefile`, `VERSION`,
  `.gitignore` y `.gitattributes` globales.
- Gobernanza: `README.md` raiz, `LICENSE` (MIT + nota institucional),
  `CITATION.cff`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`,
  `CONTRIBUTORS.md`, `ACKNOWLEDGMENTS.md`.
- Documentacion de tesis: `docs/tesis/` (mapeo Word-PP3 a capitulos Markdown),
  plantillas de capitulos y anexos A-E, `docs/figuras/`, `docs/tablas/`,
  `docs/bibliografia/`, `docs/manuales/`, `docs/defensa/`,
  `docs/decisiones-arquitectura/` (ADR-001 a ADR-006).
- Benchmark empirico: reorganizacion de `docs/benchmark/` al layout canónico
  (`scripts/benchmark_analysis.py`, `datos/`, `resultados/`, `protocolo.md`,
  `README.md`); el anexo metodologico completo vive en
  `docs/benchmark/ANEXO_METODOLOGICO.md`.
- CI/CD: `ci-backend.yml`, `ci-frontend.yml`, `ci-contract.yml`,
  `release.yml`, `codeql.yml` (sustituyen al `ci.yml` monolitico),
  plantillas de issues/PR, `dependabot.yml`, `FUNDING.yml`.
- Empaquetado reproducible: `scripts/package_project.sh`,
  `scripts/package_project.py` (equivalente Windows), `scripts/verify_repo.sh`,
  `scripts/init_git_and_push.sh`, `.package-exclude`.
- `INSTALL.md`, `DELIVERABLES.md`, `ROADMAP.md`, `FAQ.md`.

### Cambiado
- El `README.md` raiz pasa de ser el del frontend al README-paraguas del
  monorepo; el documento del frontend vive en `frontend/README.md`.

[1.10.0]: https://github.com/USUARIO-PLACEHOLDER/ocpi-marcas-tesis/releases/tag/v1.10.0
