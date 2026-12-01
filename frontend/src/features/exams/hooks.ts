'use client';

/**
 * Hooks del dominio "exams" sobre TanStack Query.
 * Encapsulan el acceso al ApiClient; los componentes nunca llaman a Axios.
 */
import { useState } from 'react';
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

export function useDraft(examId: string) {
  return useQuery<DraftDictamen, ApiError>({
    queryKey: queryKeys.exams.draft(examId),
    queryFn: () => getApiClient().exams.draft(examId),
    staleTime: 30_000,
    retry: (failureCount, error) => error.code !== 'NOT_FOUND' && failureCount < 2,
  });
}

/* ----------------------------- jobs asíncronos ---------------------------- */

/** Clave de sessionStorage para sobrevivir recargas de la pestaña. */
export function activeJobStorageKey(examId: string): string {
  return `ocpi:activeJob:${examId}`;
}

export function useActiveJobId(examId: string): [string | null, (id: string | null) => void] {
  const [jobId, setJobIdState] = useState<string | null>(() => {
    if (typeof window === 'undefined') return null;
    try {
      return sessionStorage.getItem(activeJobStorageKey(examId));
    } catch {
      return null;
    }
  });

  const setJobId = (id: string | null) => {
    setJobIdState(id);
    if (typeof window === 'undefined') return;
    try {
      if (id) sessionStorage.setItem(activeJobStorageKey(examId), id);
      else sessionStorage.removeItem(activeJobStorageKey(examId));
    } catch {
      // sessionStorage puede fallar en modo privado / cuota: no es crítico.
    }
  };

  return [jobId, setJobId];
}

/**
 * Estado de un job asíncrono. Polling cada 1 s mientras QUEUED/RUNNING.
 *
 * Robustez (incidente "barra congelada"):
 *  - `refetchInterval` devuelve 1000 también cuando `data` es `undefined`
 *    (primer fetch en vuelo). Garantiza que el timer arranque aunque la
 *    primera evaluación ocurra antes del primer `data`.
 *  - `refetchIntervalInBackground: true`: el poll continúa si la pestaña
 *    pierde foco unos segundos (cambio de ventana, devtools, etc.).
 *  - `staleTime: 0`: no hay razón para cachear un job que cambia cada
 *    segundo; `refetchInterval` fuerza el fetch de todos modos.
 */
export function useJobStatus(jobId: string | null) {
  return useQuery({
    queryKey: queryKeys.jobs.status(jobId ?? 'none'),
    queryFn: () => getApiClient().exams.job(jobId as string),
    enabled: Boolean(jobId),
    staleTime: 0,
    refetchOnWindowFocus: false,
    refetchIntervalInBackground: true,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      // Sin data todavía → poll de arranque (el primer fetch puede tardar).
      // Con data → solo QUEUED/RUNNING mantienen el poll.
      if (!status) return 1000;
      return status === 'QUEUED' || status === 'RUNNING' ? 1000 : false;
    },
  });
}

/* ------------------------------- mutaciones ------------------------------- */

function invalidateExam(client: ReturnType<typeof useQueryClient>, _examId: string) {
  void client.invalidateQueries({ queryKey: queryKeys.exams.all });
  void client.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
}

/**
 * Lanza el análisis. En `onSuccess` solo invalida el detalle del examen
 * (lo que el usuario está viendo). `list` y `dashboard.summary` se
 * invalidan en `ExamDetailPage` cuando el job llega a `DONE`, evitando 3
 * refetches concurrentes en el click inicial.
 */
export function useStartAnalysis(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => getApiClient().exams.startAnalysis(examId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.detail(examId) });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

/**
 * Sube el PDF del poder y refresca las queries relacionadas.
 *
 * No dispara el análisis de IA por sí sola: el examinador debe pulsar
 * "Ejecutar análisis IA" después para que el OCR procese el nuevo PDF.
 */
export function useUploadPowerDocument(examId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ file, note }: { file: File; note?: string }) =>
      getApiClient().exams.powerDocumentUpload(examId, file, note),
    onSuccess: () => {
      toast.success(
        'PDF del poder subido. Ejecute el análisis IA para procesar el OCR.',
      );
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.power(examId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.detail(examId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.audit(examId) });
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
    mutationFn: (payload: DecisionPayload) =>
      getApiClient().exams.decision(examId, payload, { idempotencyKey: newIdempotencyKey() }),
    onSuccess: (_data, payload) => {
      invalidateExam(queryClient, examId);
      // ACCEPT/REJECT congelan el borrador en backend: refetchea `isFrozen`
      // desde GET /draft en lugar de parchear la caché a mano.
      if (payload.decision === 'accept' || payload.decision === 'reject') {
        void queryClient.invalidateQueries({ queryKey: queryKeys.exams.draft(examId) });
      }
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
    mutationFn: (payload: FeedbackPayload) =>
      getApiClient().exams.feedback(examId, payload, { idempotencyKey: newIdempotencyKey() }),
    onSuccess: () => {
      toast.success('Retroalimentación enviada al pipeline de aprendizaje activo.');
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.audit(examId) });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useResetDraft(examId: string) {
  const queryClient = useQueryClient();
  return () => queryClient.removeQueries({ queryKey: queryKeys.exams.draft(examId) });
}