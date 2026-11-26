# ROADMAP.md — Trabajo futuro

Fuente: sección "Trabajo futuro" / recomendaciones de la tesis y los ADRs.
Ordenado por prioridad para el post-defensa. El detalle de las recomendaciones
formales del documento está en `docs/tesis/capitulos/07-recomendaciones.md`.

## Corto plazo (0-3 meses)

- [ ] **Benchmark multi-site**: replicar el protocolo
      (`docs/benchmark/ANEXO_METODOLOGICO.md`) con más examinadores y, si es
      posible, más oficinas/territorios, para pasar de estudio piloto (n=3,
      single-site) a un diseño con potencia para inferencia.
- [ ] **Evaluación longitudinal del aprendizaje activo**: medir la mejora del
      motor a 6 meses (precisión vs gold standard, aceptación de la
      propuesta, reducción de retraining costosos) usando el bucle
      feedback → retraining → model_registry.
- [ ] **Cierre de deuda técnica declarada**: baseline de mypy bloqueante en
      CI (liquidar los errores históricos documentados en ci-backend.yml).
- [ ] **Cobertura frontend** hacia el objetivo de tesis completo (extender
      más allá de las 4 carpetas de dominio exigidas).

## Medio plazo (3-9 meses)

- [ ] **Integración productiva controlada en la OCPI**: pilotaje con datos
      reales en un entorno institucional gestionado (seguimiento del anexo D;
      autorización formal previa — nota institucional del LICENSE).
- [ ] **Antivirus en la carga de documentos** (ClamAV en el pipeline de
      `documents`): escaneo al upload, cuarentena y política de reintento.
- [ ] **Ampliación de la cobertura de clases Niza** del motor (más clases y
      afinidades refinadas con el glosario institucional).
- [ ] **Métricas adicionales del motor**: calibración de umbrales por clase,
      análisis de falsos negativos críticos (marcas confundibles no
      detectadas) con los seniors.
- [ ] **Internacionalización** (i18n) de la interfaz si la OCPI lo requiere
      (es/en).

## Largo plazo (9+ meses)

- [ ] **Integración con los sistemas institucionales** (IPAS/CESTO): importar
      expedientes y devolver dictámenes por las vías oficiales, según la
      estrategia definida en la tesis (TODO(P0): confirmar alcance con la
      OCPI).
- [ ] **API pública/documentada para terceros** con autenticación delegada y
      cuotas (manteniendo la política de datos de SECURITY.md).
- [ ] **Modelos multimodales de nueva generación** evaluados en modo SHADOW
      contra el estándar actual antes de cualquier promoción (ADR-006).
- [ ] **Publicación académica**: artículo con los resultados del benchmark
      ampliado y DOI estable (Zenodo) del software — actualizando
      `CITATION.cff`.

## Mantenimiento permanente

- Dependabot semanal + CodeQL semanal (ya configurados en `.github/`).
- Reproducibilidad de releases: `scripts/package_project.sh` + tags `v*`
  (release.yml).
- Cada decisión de arquitectura nueva = ADR nuevo numerado.
