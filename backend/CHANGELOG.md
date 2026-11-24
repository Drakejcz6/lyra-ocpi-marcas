# CHANGELOG — backend OCPI

Formato: [Hallazgo/épica] — fecha (ISO-8601). Convención de versiones: el
contrato se versiona en `openapi.yaml` (`info.version`, APP_VERSION).

## [1.1.0] — 2026-11-24 — Dashboard agregado server-side (hallazgo 1 de revisión senior)

### Añadido
- App `apps/dashboard` (18ª): `GET /api/v1/dashboard/summary` con permisos
  `IsAuthenticated + IsExaminerOrAbove`. Respuesta `{data: DashboardSummary}`
  camelCase con `totalPending`, `totalInAnalysis`, `totalLowConfidence`,
  `avgResolutionTimeSeconds`, `weeklySeries` (12 semanas ISO), `byNizaClass`
  (top 10) y `lastUpdated`. Consulta con `annotate/values/aggregate` (4 SQL,
  cero filas a Python) — cierra la violación RNF1/RNF03 de computar el panel
  en el cliente sobre 200k expedientes (~2 000 llamadas HTTP).
- Cache Redis de 60 s (key `dashboard:summary:v1`) con invalidación por señal
  `post_save` de `Exam` (`apps/dashboard/signals.py`) e invalidación explícita
  al completar `apps/exams/tasks.run_analysis`.
- Serializadores con esquema OpenAPI tipado para los puntos anidados
  (`{week, count}` y `{class, count}`) vía `extend_schema_field`.
- Tests (10): vacío, shape del contrato, correctitud (estados variados +
  confianzas 65/75/95), cache (`django_assert_num_queries(0)` en el 2º GET),
  invalidación por cambio de estado, invalidación al completar análisis,
  RBAC parametrizado (3 roles + 401 anónimo) y `dashboard_performance_200k`
  (`@pytest.mark.slow`, 200k filas: primera llamada <2 s = 920 ms medido;
  cache <100 ms = 1.4 ms medido). Marker `slow` registrado en pyproject.
- Tipo TS `DashboardSummary` (+ sobre `DashboardSummaryEnvelope`) en
  `src/shared/types/dashboard.ts` del frontend (contrato listo, aún sin consumir).

### Cambiado
- `config/settings/base.py`: `apps.dashboard` en `LOCAL_APPS`.
- `config/urls.py`: include de `apps.dashboard.urls` bajo `/api/v1/`.
- `.github/workflows/ci.yml`: `--cov=apps.dashboard` en el gate de cobertura.
- `apps/exams/tasks.py`: invalidación explícita del cache al completar el análisis.
- `apps/exams/models.py`: eliminado self-import TYPE_CHECKING de `ExamStatusEvent`
  (provocaba INTERNAL ERROR de mypy 1.20 al importar el grafo nuevo).
- `README.md` (sección 6 Dashboard), `docs/DEPLOYMENT.md` (§5 Monitoreo: cache Redis).

### Métricas
- Suite: 150 tests verdes (140 → 150). Cobertura gate CI: 82.3% → **85.3%**;
  `apps/dashboard` 100%.
- Rendimiento medido sobre 200 000 expedientes (SQLite en memoria):
  primera llamada **920 ms** (sin cache), segunda **1.4 ms** (cache).
