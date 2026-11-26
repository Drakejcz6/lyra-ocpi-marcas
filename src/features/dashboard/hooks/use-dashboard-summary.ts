'use client';

/**
 * Hook del resumen agregado del panel: GET /dashboard/summary vía el Adapter
 * (RNF03: una sola llamada, sin iterar /exams).
 *
 * - queryKey ['dashboard','summary'] y staleTime de 60 s: coincide con la
 *   cache Redis del backend (dashboard:summary:v1, TTL 60 s). Un refetch
 *   dentro de la ventana devuelve exactamente el payload cacheado, así que
 *   no tiene sentido repetirlo en cliente.
 * - refetchOnWindowFocus false: el refresco es EXPLICITO (botón "Actualizar"
 *   del header) o por invalidación tras mutaciones que cambian el estado de
 *   un examen (decisión del examinador, análisis iniciado/terminado), en
 *   paralelo con la invalidación server-side del cache Redis.
 */
import { useQuery } from '@tanstack/react-query';
import { getApiClient } from '@/shared/api';
import { queryKeys } from '@/shared/api/query-keys';

/** Coincide con CACHE_TTL_SECONDS = 60 del backend (apps/dashboard/selectors.py). */
const SUMMARY_STALE_TIME_MS = 60_000;

export function useDashboardSummary() {
  return useQuery({
    queryKey: queryKeys.dashboard.summary,
    queryFn: () => getApiClient().dashboard.getSummary(),
    staleTime: SUMMARY_STALE_TIME_MS,
    refetchOnWindowFocus: false,
  });
}
