'use client';

/**
 * Router interno basado en hash para la SPA de OCPI.
 * (El despliegue del sandbox expone únicamente la ruta "/" de Next.js;
 * el enrutado de la aplicación se resuelve en cliente con hash routes,
 * lo que permite deep-links tipo #/exams/2025-0147 y navegación con back/forward.)
 */
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

export interface RouteLocation {
  /** Ruta sin query, ej: "/exams/exam-2025-0147" */
  path: string;
  /** Parámetros de query, ej: { page: "2" } */
  query: Record<string, string>;
  fullHash: string;
}

function parseHash(hash: string): RouteLocation {
  const raw = hash.replace(/^#/, '') || '/';
  const [path, queryString] = raw.split('?');
  const query: Record<string, string> = {};
  if (queryString) {
    for (const pair of queryString.split('&')) {
      const [key, value] = pair.split('=');
      if (key) query[decodeURIComponent(key)] = decodeURIComponent(value ?? '');
    }
  }
  return {
    path: path.startsWith('/') ? path : `/${path}`,
    query,
    fullHash: raw,
  };
}

const RouterContext = createContext<RouteLocation>({ path: '/', query: {}, fullHash: '/' });

export function RouterProvider({ children }: { children: ReactNode }) {
  const [location, setLocation] = useState<RouteLocation>(() =>
    typeof window === 'undefined' ? { path: '/', query: {}, fullHash: '/' } : parseHash(window.location.hash),
  );

  useEffect(() => {
    const onChange = () => setLocation(parseHash(window.location.hash));
    onChange();
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);

  const value = useMemo(() => location, [location]);
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

export function useRoute(): RouteLocation {
  return useContext(RouterContext);
}

/** Navega a una ruta interna (hash). */
export function navigate(path: string, query?: Record<string, string>): void {
  if (typeof window === 'undefined') return;
  const qs = query
    ? Object.entries(query)
        .filter(([, v]) => v !== undefined && v !== '')
        .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
        .join('&')
    : '';
  const target = `#${path}${qs ? `?${qs}` : ''}`;
  if (window.location.hash === target) return;
  window.location.hash = target;
}

/**
 * Coincide una ruta contra un patrón, ej: matchRoute("/exams/:id", "/exams/a-1")
 * devuelve { id: "a-1" } o null.
 */
export function matchRoute(pattern: string, path: string): Record<string, string> | null {
  const patternParts = pattern.split('/').filter(Boolean);
  const pathParts = path.split('/').filter(Boolean);
  if (patternParts.length !== pathParts.length) return null;
  const params: Record<string, string> = {};
  for (let i = 0; i < patternParts.length; i++) {
    const p = patternParts[i];
    if (p.startsWith(':')) {
      params[p.slice(1)] = decodeURIComponent(pathParts[i]);
    } else if (p !== pathParts[i]) {
      return null;
    }
  }
  return params;
}
