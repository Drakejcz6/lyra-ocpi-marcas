/**
 * Tests del hook del resumen agregado del panel (RNF03):
 * `useDashboardSummary` consume UNA llamada a /dashboard/summary con
 * staleTime 60 s (alineado con el TTL del cache Redis del backend) y
 * refetchOnWindowFocus false (el refresco es explícito o por invalidación).
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import { act } from 'react';
import type { ReactNode } from 'react';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import { useDashboardSummary } from '@/features/dashboard/hooks/use-dashboard-summary';
import { ApiError } from '@/shared/api/api-error';
import { buildDashboardSummary } from '@/test/factories';
import { buildQueryClient } from '@/test/helpers/render-with-providers';
import type { DashboardSummary } from '@/shared/types';

const api = vi.hoisted(() => ({
  getSummary: vi.fn<() => Promise<DashboardSummary>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({ dashboard: { getSummary: api.getSummary } }),
}));

function mountHook(client: QueryClient = buildQueryClient()) {
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return renderHook(() => useDashboardSummary(), { wrapper: Wrapper });
}

beforeEach(() => {
  api.getSummary.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('useDashboardSummary — consulta agregada del panel', () => {
  it('descarga el DashboardSummary completo con una sola llamada', async () => {
    const summary = buildDashboardSummary();
    api.getSummary.mockResolvedValue(summary);
    const { result } = mountHook();

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual(summary);
    expect(result.current.data?.totalPending).toBe(12);
    expect(result.current.data?.weeklySeries).toHaveLength(3);
    expect(api.getSummary).toHaveBeenCalledTimes(1);
  });

  it('expone el error del contrato y permite reintentar', async () => {
    api.getSummary
      .mockRejectedValueOnce(new ApiError('SERVER', 'No se pudo calcular el resumen.', 500))
      .mockResolvedValueOnce(buildDashboardSummary());
    const { result } = mountHook();

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error?.message).toBe('No se pudo calcular el resumen.');

    await act(async () => {
      await result.current.refetch();
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.getSummary).toHaveBeenCalledTimes(2);
  });

  it('permite el estado vacío del contrato (todos los indicadores en 0)', async () => {
    api.getSummary.mockResolvedValue(
      buildDashboardSummary({
        totalPending: 0,
        totalInAnalysis: 0,
        totalLowConfidence: 0,
        avgResolutionTimeSeconds: 0,
        weeklySeries: [],
        byNizaClass: [],
      }),
    );
    const { result } = mountHook();

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.totalPending).toBe(0);
    expect(result.current.data?.weeklySeries).toEqual([]);
  });

  it('respeta el staleTime de 60 s: no refetch dentro de la ventana, sí después', async () => {
    // Caché persistente entre montajes (gcTime > 0) para probar staleTime real.
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: 5 * 60_000, refetchOnWindowFocus: false } },
    });
    api.getSummary.mockResolvedValue(buildDashboardSummary());

    const first = mountHook(client);
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    expect(api.getSummary).toHaveBeenCalledTimes(1);
    first.unmount();

    // Remonte inmediato: los datos siguen frescos (staleTime 60 s) → caché, sin HTTP.
    const second = mountHook(client);
    expect(second.result.current.data).toBeDefined();
    expect(api.getSummary).toHaveBeenCalledTimes(1);
    second.unmount();

    // El reloj del sistema avanza 61 s → la caché caduca → refetch.
    vi.setSystemTime(new Date(Date.now() + 61_000));
    const third = mountHook(client);
    await waitFor(() => expect(api.getSummary).toHaveBeenCalledTimes(2));
    expect(third.result.current.isSuccess).toBe(true);
  });

  it('no vuelve a consultar al cambiar el foco de la ventana (refetchOnWindowFocus false)', async () => {
    api.getSummary.mockResolvedValue(buildDashboardSummary());
    const { result } = mountHook();
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    act(() => {
      window.dispatchEvent(new Event('visibilitychange'));
      window.dispatchEvent(new Event('focus'));
    });
    await act(async () => {
      await Promise.resolve();
    });
    expect(api.getSummary).toHaveBeenCalledTimes(1);
  });
});
