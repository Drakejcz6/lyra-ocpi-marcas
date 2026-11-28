import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

/**
 * Configuración de la suite de tests frontend (Vitest + RTL + jsdom).
 *
 * Alcance de cobertura (RNF de calidad del TFG): ≥70 % en statements/branches/
 * functions/lines para las cuatro carpetas de dominio:
 *   - src/shared/ui          (componentes presentacionales compartidos)
 *   - src/features/exams     (dominio del examen sustantivo)
 *   - src/features/auth      (autenticación institucional)
 *   - src/features/dashboard (panel con resumen agregado, RNF03)
 *
 * Exclusiones explícitas: tipos generados por openapi-typescript, mocks,
 * infraestructura de tests y los propios archivos de test.
 */
const COVERAGE_THRESHOLDS = { statements: 70, branches: 70, functions: 70, lines: 70 } as const;

export default defineConfig({
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
    /** Margen holgado para renders de páginas completas con Radix + Recharts. */
    testTimeout: 20_000,
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html', 'json-summary'],
      reportsDirectory: 'coverage',
      include: [
        'src/shared/ui/**',
        'src/features/exams/**',
        'src/features/auth/**',
        'src/features/dashboard/**',
      ],
      exclude: [
        'src/shared/types/generated.ts',
        'src/mocks/**',
        'src/test/**',
        '**/*.test.{ts,tsx}',
        '**/*.d.ts',
        // Barriles de reexportación: sin lógica que cubrir.
        'src/**/index.ts',
      ],
      thresholds: {
        'src/shared/ui/**': { ...COVERAGE_THRESHOLDS },
        'src/features/exams/**': { ...COVERAGE_THRESHOLDS },
        'src/features/auth/**': { ...COVERAGE_THRESHOLDS },
        'src/features/dashboard/**': { ...COVERAGE_THRESHOLDS },
      },
    },
  },
});
