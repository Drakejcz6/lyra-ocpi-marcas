## Descripción

<!-- Qué cambia y por qué. Referencia al issue: Closes #NN -->

## Tipo de cambio

- [ ] `feat` — funcionalidad nueva
- [ ] `fix` — corrección de defecto
- [ ] `docs` — documentación (tesis/benchmark/anexos)
- [ ] `refactor` — sin cambio de comportamiento
- [ ] `test` — solo tests
- [ ] `ci` / `chore` — tooling, empaquetado, gobernanza

## Checklist obligatoria

- [ ] Tests locales pasan: backend `pytest -q -m "not slow"` (PostgreSQL 16) y
      frontend `bun run test` + `bun run test:coverage`
- [ ] Lint/tipos: `ruff check` + `black --check` / `bun run lint` + `tsc --noEmit`
- [ ] Si toca el contrato: `sh scripts/check_ts_contract.sh` (y schema
      regenerado + versionado si es breaking)
- [ ] CHANGELOG del subproyecto actualizado (y `VERSION`/`CITATION.cff` si
      cambia la versión)
- [ ] Documentación afectada actualizada (docs/, ADR nuevo si es una decisión
      de arquitectura)
- [ ] Sin secretos, sin `.env`, sin datos personales de expedientes reales
- [ ] Conventional Commits en los mensajes

## Notas para el revisor

<!-- Riesgos, puntos a mirar con lupa, cómo probarlo manualmente -->
