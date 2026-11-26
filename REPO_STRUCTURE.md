# REPO_STRUCTURE.md — Estructura del monorepo OCPI · Marcas Tesis

Este documento describe el árbol completo del monorepo y el propósito de cada
carpeta. Es verificable: tras clonar, `bash scripts/verify_repo.sh` comprueba
los archivos críticos de esta estructura.

> **Nota sobre este entorno de autoría:** el envoltorio se generó en un
> entorno de desarrollo donde el código frontend vive en la raíz (`src/`,
> `package.json`, etc.) y el backend ya existía como carpeta `backend/`.
> En la máquina final del alumno, ese mismo código frontend debe residir en
> **`frontend/`** — es la estructura que documenta este archivo y la que
> esperan los workflows de CI y los scripts de empaquetado.

## Árbol raíz

```
ocpi-marcas-tesis/
│
│  # ── Gobernanza raíz ─────────────────────────────────────────────────────
├── README.md                  # README-paraguas: tesis, stack, quickstart, enlaces
├── REPO_STRUCTURE.md          # Este archivo: árbol comentado del monorepo
├── INSTALL.md                 # Instalación end-to-end (Linux/macOS/Windows-WSL2)
├── DELIVERABLES.md            # Checklist de la entrega con estado por ítem
├── LICENSE                    # MIT + nota institucional (OCPI/CUJAE)
├── CITATION.cff               # Metadatos de citación (CFF 1.2.0, DOI placeholder)
├── CHANGELOG.md               # Índice de versiones (enlaza backend/ y frontend/)
├── CONTRIBUTING.md            # Flujo de PR, Conventional Commits, estándares
├── SECURITY.md                # Política de vulnerabilidades y datos
├── CODE_OF_CONDUCT.md         # Contributor Covenant 2.1 adaptado
├── CONTRIBUTORS.md            # Autor, tutor y agradecimientos
├── ACKNOWLEDGMENTS.md         # Agradecimientos institucionales
├── ROADMAP.md                 # Trabajo futuro (multi-site, longitudinal, ClamAV…)
├── FAQ.md                     # Preguntas frecuentes operativas
├── Makefile                   # make install/test/lint/docker-up/package/clean
├── VERSION                    # Versión del monorepo ("1.10.0")
├── .gitignore                 # Global bien pensado (backend+frontend+paquete)
├── .gitattributes             # LF por defecto, CRLF solo .bat/.cmd/.ps1
├── .package-exclude           # Exclusiones extra para el empaquetado (opcional)
│
│  # ── Backend (EXISTE — Django 5.2 + DRF 3.16, no se regenera) ────────────
├── backend/
│   ├── manage.py
│   ├── requirements.txt       # dependencias de producción
│   ├── requirements-dev.txt   # dependencias de desarrollo/tests
│   ├── pyproject.toml         # tooling: ruff, black, mypy, pytest, uv
│   ├── uv.lock                # lockfile de uv (reproducible)
│   ├── conftest.py            # fixtures pytest globales
│   ├── openapi.yaml           # CONTRATO API 3.1 — fuente de verdad
│   ├── openapi.json           # espejo JSON del contrato (regenerable con spectacular; verificar formato)
│   ├── .env.example           # plantilla de variables (SECRET_KEY, DATABASE_URL, APP_VERSION...)
│   ├── .dockerignore
│   ├── docker-compose.yml     # API + PostgreSQL 16 + Redis + nginx
│   ├── Dockerfile + docker/   # imagen y entrypoint
│   ├── nginx/default.conf
│   ├── config/                # settings base/dev/prod/test, urls, celery, wsgi/asgi
│   ├── apps/                  # 18 apps Django (ver desglose abajo)
│   ├── scripts/               # run_schemathesis.sh, check_ts_contract.sh
│   ├── docs/                  # REAL_AI_ENGINE.md, DEPLOYMENT.md, APPS_AUDIT_DB_COMPAT.md
│   ├── README.md, CHANGELOG.md
│   └── media_test/            # PDFs de prueba (excluidos del empaquetado final)
│
│  # ── Frontend (EXISTE — Next.js 16 + React 19, no se regenera) ───────────
├── frontend/
│   ├── src/
│   │   ├── app/               # AppRoot, providers, hash router, layouts
│   │   ├── features/          # auth, dashboard, exams, batch, glossary, admin, users
│   │   ├── shared/
│   │   │   ├── api/           # Adapter: MockApiClient / HttpApiClient (NEXT_PUBLIC_USE_MOCKS)
│   │   │   ├── types/         # dashboard.ts + generated.ts (openapi-typescript)
│   │   │   ├── ui/            # Data table, badges, diálogos compartidos
│   │   │   ├── lib/           # format (America/Havana), rbac, pdf
│   │   │   └── hooks/, config/
│   │   └── components/ui/     # shadcn/ui (New York)
│   ├── public/
│   ├── package.json           # scripts: dev/build/lint/test/test:coverage
│   ├── tsconfig.json          # TypeScript strict
│   ├── tailwind.config.ts, next.config.ts, postcss.config.mjs, eslint.config.mjs
│   ├── vitest.config.ts       # Vitest + RTL, cobertura ≥ 70% en dominio
│   ├── .env.example
│   └── README.md, CHANGELOG.md
│
│  # ── Documentación de la tesis ────────────────────────────────────────────
├── docs/
│   ├── README.md              # Índice general de toda la documentación
│   ├── tesis/                 # Capítulos, mapeo del Word PP3, PDFs exportados
│   ├── anexos/                # Anexos A-E (requisitos, diseño, manuales, benchmark)
│   ├── figuras/               # fig-XX-descripcion.png (convención APA)
│   ├── tablas/                # tabla-XX-descripcion.md (formato APA)
│   ├── bibliografia/          # referencias.bib + guía de citación
│   ├── benchmark/             # Protocolo + script de análisis + datos anonimizados
│   ├── defensa/               # Guion, preguntas del tribunal, diapositivas
│   ├── manuales/              # Manual de usuario, técnico e instalación
│   └── decisiones-arquitectura/  # ADR-001 a ADR-006
│
│  # ── Herramientas del monorepo ────────────────────────────────────────────
├── scripts/
│   ├── package_project.sh     # Empaquetado .zip reproducible (Linux/macOS/WSL2)
│   ├── package_project.py     # Equivalente cross-platform (Windows)
│   ├── verify_repo.sh         # Verifica archivos críticos antes de entregar
│   ├── init_git_and_push.sh   # git init + primer commit + instrucciones de push
│   └── README.md              # Documentación de cada script y sus flags
│
│  # ── CI/CD y gobernanza GitHub ────────────────────────────────────────────
├── .github/
│   ├── workflows/             # ci-backend, ci-frontend, ci-contract, release, codeql
│   ├── ISSUE_TEMPLATE/        # bug, feature, question, thesis_feedback + config
│   ├── PULL_REQUEST_TEMPLATE.md
│   ├── dependabot.yml
│   └── FUNDING.yml            # (comentado — no aplica a un TFG)
│
│  # ── Generados (ignorados por git) ────────────────────────────────────────
└── dist/                      # .zip del entregable + .sha256 (scripts/package_project.*)
```

## Desglose de `backend/apps/` (18 apps)

| App | Propósito |
|---|---|
| `common` | Utilidades transversales: cifrado PII (`crypto.py`), bloqueos pesimistas, idempotencia, throttling, middleware, paginación, comandos de mantenimiento (`rotate_pii_key`) |
| `accounts` | Usuarios, roles (examinador/admin), autenticación JWT y throttling de login |
| `audit` | Auditoría en 4 capas con cadena append-only verificable (`verify_audit_chain`) |
| `ai_engine` | Motor IA: interfaces, registry y stub deterministic para tests |
| `exams` | Núcleo del examen: expedientes, análisis, orquestación |
| `trademarks` | Datos de la marca solicitada (signo, clases, productos/servicios) |
| `interference` | Similaridad con marcas anteriores (visual/fonética/semántica) |
| `niza` | Clasificación de Niza y afinidad de clases |
| `distinctiveness` | Distintividad del signo |
| `documents` | Documentos del expediente con validación de potencia |
| `dictamen` | Borradores de dictamen con revisiones congeladas y plantilla HTML |
| `decisions` | Decisión final del examinador (human-in-the-loop) |
| `feedback` | Feedback del examinador → aprendizaje activo, retención/anonimización |
| `admin_ops` | Operaciones admin: retraining, alertas, throttling |
| `model_registry` | Versiones del modelo IA (ACTIVE/SHADOW/ARCHIVED) con rollback |
| `batch` | Procesamiento por lotes idempotente con throttling y retención |
| `glossary` | Glosario terminológico para el análisis semántico |
| `dashboard` | Métricas agregadas (`GET /api/v1/dashboard/summary`, cache 1.4 ms) |

## Desglose de `frontend/src/features/`

| Feature | Propósito |
|---|---|
| `auth` | Login JWT, guardas por rol, tokens en memoria |
| `dashboard` | Panel con resumen agregado desde `GET /exams` y `dashboard/summary` |
| `exams` | Lista y detalle del examen (pestañas: resumen, interferencias, Niza, distintividad, documentos, dictamen, feedback, auditoría) |
| `batch` | Carga y seguimiento de lotes idempotentes |
| `glossary` | Gestión del glosario |
| `admin` | Administración: usuarios, auditoría, versiones del modelo, retraining, monitoreo |
| `users` | Gestión de usuarios |

## Desglose de `docs/`

| Carpeta | Contenido |
|---|---|
| `tesis/` | `README.md` mapea el documento Word "PP3 Julio Cesar Drake González.docx" a los capítulos de `capitulos/` (00-resumen … 08-referencias); `pdf/` para las exportaciones |
| `anexos/` | A: requisitos · B: diseño · C: manual usuario · D: manual instalación · E: benchmark |
| `figuras/` | `fig-XX-descripcion.png` (300 dpi), indexadas en el README de la carpeta |
| `tablas/` | `tabla-XX-descripcion.md` en formato APA 7 |
| `bibliografia/` | `referencias.bib` (BibTeX) + guía de uso con LaTeX/Pandoc |
| `benchmark/` | `README.md` (índice) · `protocolo.md` (diseño experimental resumido) · `ANEXO_METODOLOGICO.md` (diseño completo, pre-registro) · `scripts/benchmark_analysis.py` · `datos/` (CSVs anonimizados; ejemplos `*_ejemplo.csv`) · `resultados/` (salida real) · `resultados_demo/` (evidencia validada) · `consentimiento_informado.md` · `guion_examinador.md` · `plantillas_capitulo.md` (tablas APA 1-8) |
| `defensa/` | `guion-defensa.md` · `preguntas-tribunal.md` · `diapositivas/` |
| `manuales/` | `manual-usuario.md` · `manual-tecnico.md` · `manual-instalacion.md` |
| `decisiones-arquitectura/` | ADR-001 monorepo · ADR-002 adapter API · ADR-003 auditoría 4 capas · ADR-004 idempotencia pesimista · ADR-005 Postgres real en tests · ADR-006 allowlist AI engine |

## Convenciones

- **Idioma**: español en documentación y nombres de carpetas de dominio
  (`tesis`, `anexos`, `figuras`); inglés en código y configuraciones
  estándar (`.gitignore`, workflows, Makefile).
- **Nombres de archivos**: kebab-case en docs (`manual-usuario.md`),
  snake_case en Python, camelCase en TypeScript, `fig-XX`/`tabla-XX` para
  figuras y tablas.
- **Secretos**: nunca en el repo (`.env` ignorado; `.env.example` como
  plantilla). Ver `SECURITY.md`.
- **Versiones**: `VERSION` raíz (y el tag `v{VERSION}` de GitHub) gobiernan
  la versión del monorepo y del paquete de entrega. La versión que reporta
  la API la fija `APP_VERSION` (entorno, default en `backend/config/settings/base.py`);
  la línea `version:` de `openapi.yaml` es un snapshot que el meta-test
  `test_openapi_sync.py` normaliza. El frontend se alinea vía `ci-contract.yml`.
