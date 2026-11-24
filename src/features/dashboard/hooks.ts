'use client';

/** Hook de métricas del panel (dashboard). */
import { useQuery } from '@tanstack/react-query';
import { getApiClient } from '@/shared/api';
import { queryKeys } from '@/shared/api/query-keys';

export function useDashboardMetrics() {
  return useQuery({
    queryKey: queryKeys.dashboard.metrics,
    queryFn: () => getApiClient().dashboard.metrics(),
  });
}
