'use client';

/**
 * Hooks del dominio "exams" sobre TanStack Query.
 * Encapsulan el acceso al ApiClient; los componentes nunca llaman a Axios.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { getApiClient } from '@/shared/api';
import { newIdempotencyKey } from '@/shared/api/idempotency';
import { queryKeys } from '@/shared/api/query-keys';
import { ApiError, normalizeError } from '@/shared/api/api-error';
import type {
  DecisionPayload,
  DraftDictamen,
  DraftUpdatePayload,
  ExamListParams,
  FeedbackPayload,
  JobStatus,
} from '@/shared/types';

/* ------------------------------- consultas ------------------------------- */

export function useExams(params: ExamListParams) {
  return useQuery({
    queryKey: queryKeys.exams.list(params),
    queryFn: () => getApiClient().exams.list(params),
    placeholderData: (previous) => previous,
  });
}

export function useExam(id: string, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: queryKeys.exams.detail(id),
    queryFn: () => getApiClient().exams.detail(id),
    enabled: Boolean(id) && options?.enabled !== false,
  });
}

export function useInterferences(examId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.exams.interferences(examId),
    queryFn: () => getApiClient().exams.interferences(examId),
    enabled: Boolean(examId) && enabled,
  });
}

export function useNizaValidation(examId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.exams.niza(examId),
    queryFn: () => getApiClient().exams.nizaValidation(examId),
    enabled: Boolean(examId) && enabled,
  });
}

export function useDistinctiveness(examId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.exams.distinctiveness(examId),
    queryFn: () => getApiClient().exams.distinctiveness(examId),
    enabled: Boolean(examId) && enabled,
  });
}

export function usePowerValidation(examId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.exams.power(examId),
    queryFn: () => getApiClient().exams.powerValidation(examId),
    enabled: Boolean(examId) && enabled,
  });
}

export function useExamAudit(examId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.exams.audit(examId),
    queryFn: () => getApiClient().exams.audit(examId),
    enabled: Boolean(examId) && enabled,
  });
}

/**
 * Borrador de dictamen (leído desde la caché; se llena al generarlo o editarlo,
 * porque el contrato define POST/PATCH y no un GET dedicado).
 */
export function useDraft(examId: string) {
  const queryClient = useQueryClient();
  return useQuery<DraftDictamen, ApiError>({
    queryKey: queryKeys.exams.draft(examId),
    queryFn: () => {
      const cached = queryClient.getQueryData<DraftDictamen>(queryKeys.exams.draft(examId));
      if (cached) return Promise.resolve(cached);
      return Promise.reject(
        new ApiError('NOT_FOUND', 'Aún no se ha generado un borrador de dictamen para este examen.', 404),
      );
    },
    staleTime: Infinity,
    retry: false,
  });
}

/**
 * Estado de un job asíncrono. Polling cada 2s solo mientras esté activo.
 * (Interfaz preparada para sustituirlo por WebSocket/SSE sin cambiar la UI.)
 */
export function useJobStatus(jobId: string | null, onDone?: (result: JobStatus) => void) {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: queryKeys.jobs.status(jobId ?? 'none'),
    queryFn: () => getApiClient().exams.job(jobId as string),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'QUEUED' || status === 'RUNNING' ? 2000 : false;
    },
  });
}

/* ------------------------------- mutaciones ------------------------------- */

function invalidateExam(client: ReturnType<typeof useQueryClient>, examId: string) {
  void client.invalidateQueries({ queryKey: queryKeys.exams.all });
  // La decisión cambia el estado del examen -> invalida el resumen agregado
  // del panel (el backend, en paralelo, borra su cache Redis dashboard:summary).
  void client.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
}

export function useStartAnalysis(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => getApiClient().exams.startAnalysis(examId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.detail(examId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.list() });
      // El análisis mueve el examen a IN_ANALYSIS: el resumen del panel cambia.
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useGenerateDraft(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => getApiClient().exams.generateDraft(examId),
    onSuccess: (draft) => {
      queryClient.setQueryData(queryKeys.exams.draft(examId), draft);
      toast.success(`Borrador de dictamen generado (v${draft.version}).`);
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.audit(examId) });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useUpdateDraft(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: DraftUpdatePayload) => getApiClient().exams.updateDraft(examId, payload),
    onSuccess: (draft) => {
      queryClient.setQueryData(queryKeys.exams.draft(examId), draft);
      toast.success('Borrador guardado con correcciones del examinador.');
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.audit(examId) });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useDecision(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    // Clave nueva POR submit: los reintentos de red reutilizan la misma clave
    // y el backend responde replay sin duplicar la decisión.
    mutationFn: (payload: DecisionPayload) =>
      getApiClient().exams.decision(examId, payload, { idempotencyKey: newIdempotencyKey() }),
    onSuccess: (_data, payload) => {
      invalidateExam(queryClient, examId);
      const messages: Record<DecisionPayload['decision'], string> = {
        accept: 'Recomendación aceptada. El examen quedó registrado.',
        correct: 'Corrección registrada. El examen pasa a revisión.',
        reject: 'Recomendación rechazada. Se registró la decisión humana.',
      };
      toast.success(messages[payload.decision]);
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.audit(examId) });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useFeedback(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    // Clave nueva POR submit: el doble submit por reintento no contamina el
    // aprendizaje activo con feedback duplicado.
    mutationFn: (payload: FeedbackPayload) =>
      getApiClient().exams.feedback(examId, payload, { idempotencyKey: newIdempotencyKey() }),
    onSuccess: () => {
      toast.success('Retroalimentación enviada al pipeline de aprendizaje activo.');
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.audit(examId) });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

/** Borra el borrador en caché (regenerar). */
export function useResetDraft(examId: string) {
  const queryClient = useQueryClient();
  return () => queryClient.removeQueries({ queryKey: queryKeys.exams.draft(examId) });
}
