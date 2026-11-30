'use client';

/**
 * Layout principal autenticado: sidebar con navegación por rol, header con
 * usuario/institución, breadcrumbs y footer sticky (min-h-screen flex-col + mt-auto).
 *
 * Filtrado por rol (coherente con el backend, apps/common/exam_access.py):
 *  - EXAMINER y SUPERVISOR: ven la sección "Examen" completa (Panel, Cola,
 *    Lotes, Glosario) porque son roles de negocio.
 *  - ADMIN: NO accede a negocio. Solo ve "Panel" (landing universal) y la
 *    sección "Administración". Si el sidebar le mostrara "Cola de exámenes"
 *    o "Lotes", al pulsar recibiría 403 del backend (incoherencia UX).
 *  - `Panel` (`/`) no lleva `roles`: es la landing común y muestra contenido
 *    adaptado al rol desde dentro del propio componente.
 */
import type { ReactNode } from 'react';
import {
  Activity,
  BookOpenText,
  Building2,
  Cpu,
  FileClock,
  FileStack,
  Gavel,
  LayoutDashboard,
  LogOut,
  Moon,
  ScrollText,
  Sun,
  UsersRound,
} from 'lucide-react';
import { useTheme } from 'next-themes';
import { Badge } from '@/components/ui/badge';
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from '@/components/ui/breadcrumb';
import { Button } from '@/components/ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet';
import { APP_META } from '@/shared/config/env';
import { fullName, initials } from '@/shared/lib/format';
import { ROLE_SHORT_LABELS } from '@/shared/lib/rbac';
import { cn } from '@/lib/utils';
import { navigate, useRoute } from '@/app/router/router';
import { useAuthStore } from '@/features/auth/auth-store';
import { useLogout } from '@/features/auth/hooks';
import type { Role } from '@/shared/types';

export interface NavItem {
  label: string;
  path: string;
  icon: ReactNode;
  roles?: Role[];
  /** Ruta de breadcrumb padre, ej: { label: 'Administración', path: '/admin/monitoring' } */
  parent?: { label: string };
}

/**
 * Roles con acceso a negocio (expedientes). ADMIN gestiona el sistema y no
 * debe ver la sección "Examen". Coincide con apps/niza/permissions.py
 * (ROLE_EXAMINER, ROLE_SUPERVISOR) y apps/common/exam_access.py.
 */
const BUSINESS_ROLES: Role[] = ['EXAMINER', 'SUPERVISOR'];

const NAV_SECTIONS: { title: string; items: NavItem[] }[] = [
  {
    title: 'Examen',
    items: [
      // Panel: landing universal, el componente decide qué mostrar según rol.
      { label: 'Panel', path: '/', icon: <LayoutDashboard className="size-4" aria-hidden /> },
      // Resto de la sección: solo negocio (EXAMINER/SUPERVISOR).
      { label: 'Cola de exámenes', path: '/exams', icon: <FileStack className="size-4" aria-hidden />, roles: BUSINESS_ROLES },
      { label: 'Lotes de documentos', path: '/batch', icon: <FileClock className="size-4" aria-hidden />, roles: BUSINESS_ROLES },
      { label: 'Glosario Niza', path: '/glossary', icon: <BookOpenText className="size-4" aria-hidden />, roles: BUSINESS_ROLES },
    ],
  },
  {
    title: 'Administración',
    items: [
      { label: 'Monitoreo del modelo', path: '/admin/monitoring', icon: <Activity className="size-4" aria-hidden />, roles: ['ADMIN'], parent: { label: 'Administración' } },
      { label: 'Versiones del modelo', path: '/admin/model-versions', icon: <Cpu className="size-4" aria-hidden />, roles: ['ADMIN'], parent: { label: 'Administración' } },
      { label: 'Re-entrenamiento', path: '/admin/retraining', icon: <Cpu className="size-4" aria-hidden />, roles: ['ADMIN'], parent: { label: 'Administración' } },
      { label: 'Auditoría', path: '/admin/audit', icon: <ScrollText className="size-4" aria-hidden />, roles: ['ADMIN'], parent: { label: 'Administración' } },
      { label: 'Usuarios y roles', path: '/users', icon: <UsersRound className="size-4" aria-hidden />, roles: ['ADMIN'], parent: { label: 'Administración' } },
    ],
  },
];

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const user = useAuthStore((s) => s.user);
  const route = useRoute();
  const activePath = route.path;

  return (
    <div className="flex h-full flex-col gap-6 overflow-y-auto scrollbar-slim">
      <div className="flex items-center gap-3 px-2">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sidebar-primary text-sidebar-primary-foreground">
          <Building2 className="size-5" aria-hidden />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold tracking-tight">{APP_META.institutionShort}</p>
          <p className="truncate text-xs text-sidebar-foreground/70">Registro de Marcas</p>
        </div>
      </div>

      <nav className="flex-1 space-y-5 px-2" aria-label="Navegación principal">
        {NAV_SECTIONS.map((section) => {
          // Un item es visible si (a) no tiene restricción de rol, o
          // (b) el usuario está autenticado y su rol está en la lista.
          const items = section.items.filter((item) => {
            if (!item.roles) return true;
            return Boolean(user && item.roles.includes(user.role));
          });
          if (items.length === 0) return null;
          return (
            <div key={section.title}>
              <p className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-sidebar-foreground/50">
                {section.title}
              </p>
              <ul className="space-y-1">
                {items.map((item) => {
                  const isActive = item.path === '/' ? activePath === '/' : activePath.startsWith(item.path);
                  return (
                    <li key={item.path}>
                      <a
                        href={`#${item.path}`}
                        onClick={onNavigate}
                        aria-current={isActive ? 'page' : undefined}
                        className={cn(
                          'flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-sidebar-ring',
                          isActive
                            ? 'bg-sidebar-accent font-medium text-sidebar-accent-foreground'
                            : 'text-sidebar-foreground/80 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground',
                        )}
                      >
                        <span aria-hidden>{item.icon}</span>
                        {item.label}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </nav>

      <div className="rounded-lg bg-sidebar-accent/50 p-3 text-xs text-sidebar-foreground/70">
        <p className="flex items-center gap-1.5 font-medium text-sidebar-foreground/90">
          <Gavel className="size-3.5" aria-hidden />
          Principio de decisión humana
        </p>
        <p className="mt-1 leading-relaxed">La IA nunca decide sola: toda recomendación requiere aceptación, corrección o rechazo del examinador.</p>
      </div>
    </div>
  );
}

function Breadcrumbs() {
  const route = useRoute();
  const path = route.path;

  const crumbs: { label: string; href?: string }[] = [{ label: 'Inicio', href: '#/' }];
  const sectionEntries = NAV_SECTIONS.flatMap((s) => s.items);
  let matched: { item: NavItem; base: string } | null = null;
  for (const item of sectionEntries) {
    const base = item.path === '/' ? '/' : item.path;
    if (base !== '/' && path.startsWith(base)) {
      matched = { item, base };
    }
  }
  if (matched) {
    if (matched.item.parent) {
      crumbs.push({ label: matched.item.parent.label });
    }
    if (path === matched.base) {
      crumbs.push({ label: matched.item.label });
    } else {
      crumbs.push({ label: matched.item.label, href: `#${matched.base}` });
      crumbs.push({ label: 'Detalle' });
    }
  }

  return (
    <Breadcrumb>
      <BreadcrumbList>
        {crumbs.map((crumb, index) => (
          <span key={`${crumb.label}-${index}`} className="flex items-center gap-1.5">
            {index > 0 && <BreadcrumbSeparator />}
            {crumb.href && index < crumbs.length - 1 ? (
              <BreadcrumbLink asChild>
                <a href={crumb.href}>{crumb.label}</a>
              </BreadcrumbLink>
            ) : (
              <BreadcrumbPage className={index === crumbs.length - 1 ? '' : 'text-muted-foreground'}>
                {crumb.label}
              </BreadcrumbPage>
            )}
          </span>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  );
}

export function AppLayout({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const logout = useLogout();
  const { theme, setTheme } = useTheme();

  const displayName = user ? fullName(user) : 'Usuario';
  const roleLabel = user ? ROLE_SHORT_LABELS[user.role] : '';

  return (
    <div className="flex min-h-screen flex-col bg-background">
      {/* Sidebar desktop */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 bg-sidebar text-sidebar-foreground lg:block" aria-label="Barra lateral">
        <SidebarContent />
      </aside>

      <div className="flex min-h-screen flex-col lg:pl-64">
        {/* Header */}
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur sm:px-6">
          <Sheet>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Abrir navegación">
                <LayoutDashboard className="size-5" aria-hidden />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-72 bg-sidebar p-4 text-sidebar-foreground">
              <SheetTitle className="sr-only">Navegación principal</SheetTitle>
              <SidebarContent onNavigate={() => document.body.click()} />
            </SheetContent>
          </Sheet>

          <Breadcrumbs />

          <div className="ml-auto flex items-center gap-2">
            <Button
              variant="ghost"
              size="icon"
              aria-label={theme === 'dark' ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'}
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            >
              {theme === 'dark' ? <Sun className="size-4" aria-hidden /> : <Moon className="size-4" aria-hidden />}
            </Button>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring" aria-label="Menú de usuario">
                  <span className="flex size-8 items-center justify-center rounded-full bg-primary/15 text-xs font-semibold text-primary">
                    {user ? initials(user) : '—'}
                  </span>
                  <span className="hidden text-left sm:block">
                    <span className="block max-w-44 truncate font-medium leading-tight">{displayName}</span>
                    <span className="block text-xs leading-tight text-muted-foreground">{roleLabel}</span>
                  </span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel>
                  <p className="font-medium">{displayName}</p>
                  <p className="text-xs font-normal text-muted-foreground">{user?.email}</p>
                  <Badge variant="secondary" className="mt-1.5">{roleLabel}</Badge>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => logout.mutate()} className="text-destructive focus:text-destructive">
                  <LogOut className="size-4" aria-hidden />
                  Cerrar sesión
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        {/* Contenido */}
        <main id="contenido" className="flex-1 px-4 py-6 sm:px-6">
          <div className="mx-auto w-full max-w-[1400px]">{children}</div>
        </main>

        {/* Footer sticky */}
        <footer className="mt-auto border-t bg-muted/40 px-4 py-3 sm:px-6">
          <div className="mx-auto flex w-full max-w-[1400px] flex-col items-center justify-between gap-1 text-xs text-muted-foreground sm:flex-row">
            <p>
              {APP_META.institution} — {APP_META.systemName}
            </p>
            <p>
              {APP_META.version} · Zona horaria America/Havana · Human-in-the-loop
            </p>
          </div>
        </footer>
      </div>
    </div>
  );
}