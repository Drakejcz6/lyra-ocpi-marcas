'use client';

/**
 * AppRoot: raíz de la SPA. Coordina:
 *  - espera de montaje (evita hydration mismatch con hash routing),
 *  - restauración de sesión con useMe,
 *  - resolución de ruta (matchRoute) y guardas de sesión/rol,
 *  - layouts (login a pantalla completa vs. AppLayout autenticado).
 */
import { useEffect, useSyncExternalStore } from 'react';
import { Building2, ShieldAlert } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { matchRoute, navigate, RouterProvider, useRoute } from '@/app/router/router';
import { ROUTES } from '@/app/router/routes';
import { AppLayout } from '@/app/layouts/app-layout';
import { AppProviders } from '@/app/providers/app-providers';
import { canAccess } from '@/shared/lib/rbac';
import { useAuthStore } from '@/features/auth/auth-store';
import { useMe } from '@/features/auth/hooks';

function AppShell() {
  const route = useRoute();
  const user = useAuthStore((s) => s.user);
  const status = useAuthStore((s) => s.status);
  const meQuery = useMe(status === 'unknown');

  // Sin sesión: redirigir a login (efecto, nunca durante el render).
  useEffect(() => {
    if (status === 'unauthenticated' && route.path !== '/login') {
      navigate('/login');
    }
  }, [status, route.path]);

  // Sesión restaurada inválida (401 en /me): al login.
  useEffect(() => {
    if (meQuery.isError && status === 'unauthenticated' && route.path !== '/login') {
      navigate('/login');
    }
  }, [meQuery.isError, status, route.path]);

  if (status === 'unknown') {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background" aria-busy>
        <div className="flex size-12 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <Building2 className="size-6" aria-hidden />
        </div>
        <p className="text-sm text-muted-foreground">Restaurando sesión…</p>
        <div className="w-64 space-y-2">
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-3/4" />
        </div>
      </div>
    );
  }

  const matched = ROUTES.map((r) => ({ route: r, params: matchRoute(r.path, route.path) })).find(
    (m) => m.params !== null,
  );

  if (!matched || matched.params === null) {
    return <NotFoundView onHome={() => navigate('/')} />;
  }

  const { route: matchedRoute, params } = matched;
  const Component = matchedRoute.component;

  // Ruta pública (login).
  if (matchedRoute.isPublic) {
    if (user) {
      // Ya autenticado: al panel según rol (efecto).
      return <AlreadyAuthenticatedRedirect />;
    }
    return <Component params={params} />;
  }

  // Guarda de sesión.
  if (!user) {
    return <RedirectToLogin />;
  }

  // Guarda de rol.
  if (!canAccess(user.role, matchedRoute.roles)) {
    return <ForbiddenView role={user.role} onHome={() => navigate('/')} />;
  }

  return (
    <AppLayout>
      <Component params={params} />
    </AppLayout>
  );
}

function AlreadyAuthenticatedRedirect() {
  const user = useAuthStore((s) => s.user);
  useEffect(() => {
    if (user?.role === 'ADMIN') navigate('/admin/monitoring');
    else navigate('/');
  }, [user?.role]);
  return null;
}

function RedirectToLogin() {
  useEffect(() => {
    navigate('/login');
  }, []);
  return null;
}

function NotFoundView({ onHome }: { onHome: () => void }) {
  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <Card className="max-w-md text-center">
        <CardHeader>
          <CardTitle className="text-2xl">Página no encontrada</CardTitle>
          <CardDescription>La dirección solicitada no existe dentro del sistema.</CardDescription>
        </CardHeader>
        <CardContent>
          <Button onClick={onHome}>Ir al panel</Button>
        </CardContent>
      </Card>
    </div>
  );
}

function ForbiddenView({ role, onHome }: { role: string; onHome: () => void }) {
  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <Card className="max-w-lg text-center">
        <CardHeader>
          <div
            className="mx-auto flex size-12 items-center justify-center rounded-full bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300"
            aria-hidden
          >
            <ShieldAlert className="size-6" />
          </div>
          <CardTitle className="mt-3 text-2xl">Acceso restringido</CardTitle>
          <CardDescription>
            Su rol ({role}) no tiene permisos para esta sección. Solo el Administrador puede acceder.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex justify-center">
          <Button onClick={onHome}>Volver al panel</Button>
        </CardContent>
      </Card>
    </div>
  );
}

const emptySubscribe = () => () => undefined;

export function AppRoot() {
  // Detección canónica de hidratación sin setState en effects.
  const mounted = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  if (!mounted) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background" aria-busy>
        <div className="flex size-12 animate-pulse items-center justify-center rounded-xl bg-primary/20 text-primary">
          <Building2 className="size-6" aria-hidden />
        </div>
      </div>
    );
  }

  return (
    <AppProviders>
      <RouterProvider>
        <AppShell />
      </RouterProvider>
    </AppProviders>
  );
}
