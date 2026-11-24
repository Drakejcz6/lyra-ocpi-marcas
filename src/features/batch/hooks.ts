'use client';

/**
 * Hooks del dominio de procesamiento por lotes.
 * Sube lotes de documentos y sigue su progreso con polling cada 2s.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { getApiClient } from '@/shared/api';
import { newIdempotencyKey } from '@/shared/api/idempotency';
import { queryKeys } from '@/shared/api/query-keys';
import { normalizeError } from '@/shared/api/api-error';

export function useBatchUpload() {
  const queryClient = useQueryClient();
  return useMutation({
    // Clave nueva POR submit: reenviar el mismo lote por reintento devuelve el
    // mismo batchId (replay) sin duplicar archivos ni BatchJob.
    mutationFn: (fileNames: string[]) =>
      getApiClient().batch.upload(fileNames, { idempotencyKey: newIdempotencyKey() }),
    onSuccess: (data) => {
      toast.info('Lote encolado. El procesamiento avanza automáticamente.');
      void queryClient.invalidateQueries({ queryKey: queryKeys.batch.list });
      return data;
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

/** Estado de un lote con polling cada 2s mientras procesa. */
export function useBatchStatus(batchId: string | null) {
  return useQuery({
    queryKey: queryKeys.batch.status(batchId ?? 'none'),
    queryFn: () => getApiClient().batch.status(batchId as string),
    enabled: Boolean(batchId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'PENDING' || status === 'PROCESSING' ? 2000 : false;
    },
  });
}

export function useBatches() {
  return useQuery({
    queryKey: queryKeys.batch.list,
    queryFn: () => getApiClient().batch.list(),
  });
}
