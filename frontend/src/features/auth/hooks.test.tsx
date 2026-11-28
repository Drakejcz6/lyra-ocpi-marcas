/**
 * Tests de los hooks de autenticación: logout (siempre limpia la sesión, con
 * o sin backend disponible) y me (restauración de sesión / token inválido).
 * La navegación es real (hash router), por lo que se verifica window.location.hash.
 */
import { renderHook, waitFor } from '@testing-library/react';
import { act } from 'react';
import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi, beforeEach } from 'vitest';

import { useLogout, useMe } from '@/features/auth/hooks';
import { useAuthStore } from '@/features/auth/auth-store';
import { buildUser } from '@/test/factories';
import type { User } from '@/shared/types';

const api = vi.hoisted(() => ({
  logout: vi.fn<() => Promise<void>>(),
  me: vi.fn<() => Promise<User>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({ auth: { logout: api.logout, me: api.me } }),
}));

function wrapper(): ({ children }: { children: ReactNode }) => ReactNode {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0, refetchOnWindowFocus: false } },
  });
  return function TestWrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

beforeEach(() => {
  api.logout.mockReset();
  api.me.mockReset();
  window.location.hash = '';
  useAuthStore.setState({
    user: buildUser(),
    status: 'authenticated',
  });
});

describe('useLogout — cierre de sesión', () => {
  it('cierra sesión en el backend y limpia el estado local redirigiendo a /login', async () => {
    api.logout.mockResolvedValue(undefined);
    const { result } = renderHook(() => useLogout(), { wrapper: wrapper() });

    await act(async () => {
      result.current.mutate();
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(api.logout).toHaveBeenCalledTimes(1);
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().status).toBe('unauthenticated');
    expect(window.location.hash).toBe('#/login');
  });

  it('limpia la sesión local incluso si el backend falla', async () => {
    api.logout.mockRejectedValue(new Error('red caída'));
    const { result } = renderHook(() => useLogout(), { wrapper: wrapper() });

    await act(async () => {
      result.current.mutate();
    });

    // El hook limpia en finally: la sesión local se pierda aunque el backend no responda.
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().status).toBe('unauthenticated');
    expect(window.location.hash).toBe('#/login');
  });
});

describe('useMe — restauración de sesión', () => {
  it('devuelve el usuario autenticado del contrato', async () => {
    const user = buildUser();
    api.me.mockResolvedValue(user);
    const { result } = renderHook(() => useMe(), { wrapper: wrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.username).toBe('examinador');
    expect(api.me).toHaveBeenCalledTimes(1);
  });

  it('limpia la sesión local si el token ya no es válido (401)', async () => {
    api.me.mockRejectedValue(new Error('Sesión expirada.'));
    const { result } = renderHook(() => useMe(), { wrapper: wrapper() });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().status).toBe('unauthenticated');
  });
});
