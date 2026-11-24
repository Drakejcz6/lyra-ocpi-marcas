/**
 * Configuración del entorno.
 *
 * Equivalencia con la convención Vite solicitada en el diseño original:
 *   VITE_API_URL   -> NEXT_PUBLIC_API_URL
 *   VITE_USE_MOCKS -> NEXT_PUBLIC_USE_MOCKS
 *   VITE_APP_NAME  -> NEXT_PUBLIC_APP_NAME
 *
 * Con NEXT_PUBLIC_USE_MOCKS=true la app funciona sin backend (MockApiClient).
 * Con false se conecta a Django/DRF vía HttpApiClient (axios) sin tocar componentes.
 */
export const env = {
  apiUrl: process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1',
  useMocks: (process.env.NEXT_PUBLIC_USE_MOCKS ?? 'true') === 'true',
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
