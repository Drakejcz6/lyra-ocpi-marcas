// frontend/src/shared/config/env.ts
/**
 * Configuración del entorno.
 *
 * Equivalencia con la convención Vite solicitada en el diseño original:
 *   VITE_API_URL   -> NEXT_PUBLIC_API_URL
 *   VITE_USE_MOCKS -> NEXT_PUBLIC_USE_MOCKS
 *   VITE_APP_NAME  -> NEXT_PUBLIC_APP_NAME
 *
 * Reglas de NEXT_PUBLIC_USE_MOCKS (Next.js solo expone strings al cliente):
 *   - "true"                      -> MockApiClient (sin backend)
 *   - "false" | undefined | nada  -> HttpApiClient (backend Django/DRF real vía axios)
 *   - cualquier otro              -> HttpApiClient (fallback seguro ante typos)
 *
 * Importante: Next.js INLINEA las variables NEXT_PUBLIC_* en tiempo de build.
 * Cambiar .env.local requiere reiniciar `npm run dev` (o `npm run build`).
 * Si editas el .env sin reiniciar, el cliente sigue con el valor anterior.
 *
 * El default es `false`: si el flag falta o tiene un typo, la app apunta al
 * backend real. Activar mocks debe ser un acto deliberado (typo "true"),
 * nunca una consecuencia de olvidar copiar .env.local — ese default de antes
 * hacía que la app "no supiera qué estaba pasando" en entornos sin flag.
 */
export const env = {
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:8000/api/v1',
  // Mocks OFF por defecto; solo se activan con el literal exacto "true"
  // (case-insensitive para tolerar "True" / "TRUE").
  useMocks: (process.env.NEXT_PUBLIC_USE_MOCKS ?? 'false').toLowerCase() === 'true',
  appName: process.env.NEXT_PUBLIC_APP_NAME ?? 'OCPI · Marcas',
} as const;

/** Institución y metadatos de la aplicación. */
export const APP_META = {
  institution: 'Oficina Cubana de la Propiedad Industrial',
  institutionShort: 'OCPI',
  systemName: 'Sistema de Examen Sustantivo de Marcas',
  version: 'v1.0.0',
  timezone: 'America/Havana',
} as const;