import { AppRoot } from '@/app/AppRoot';

/**
 * Página raíz de Next.js: monta la SPA completa de OCPI
 * (todas las "rutas" de la aplicación se resuelven internamente vía hash router).
 */
export default function Page() {
  return <AppRoot />;
}
