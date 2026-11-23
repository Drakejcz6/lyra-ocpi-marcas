'use client';

/**
 * Hooks del dominio administrativo (solo rol ADMIN en el backend):
 * monitoreo, versiones, re-entrenamiento y auditoría global.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { getApiClient } from '@/shared/api';
import { queryKeys } from '@/shared/api/query-keys';
import { normalizeError } from '@/shared/api/api-error';
import type { AuditLogParams, AuditAction, JobStatus } from '@/shared/types';

export function useMonitoring() {
  return useQuery({
    queryKey: queryKeys.admin.monitoring,
    queryFn: () => getApiClient().admin.monitoring(),
  });
}

export function useModelVersions() {
  return useQuery({
    queryKey: queryKeys.admin.modelVersions,
    queryFn: () => getApiClient().admin.modelVersions(),
  });
}

export function useRollbackVersion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (versionId: string) => getApiClient().admin.rollback(versionId),
    onSuccess: (version) => {
      toast.success(`La versión ${version.version} quedó como activa.`);
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.modelVersions });
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.auditLogs() });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useRetrain() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (reason?: string) => getApiClient().admin.retrain(reason),
    onSuccess: () => {
      toast.info('Re-entrenamiento iniciado. Siga el progreso en esta misma página.');
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.auditLogs() });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

/** Progreso del job de re-entrenamiento (polling 2s mientras corre). */
export function useRetrainJob(jobId: string | null) {
  const queryClient = useQueryClient();
  return useQuery<JobStatus>({
    queryKey: queryKeys.admin.retrainJob(jobId ?? 'none'),
    queryFn: () => getApiClient().exams.job(jobId as string),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'QUEUED' || status === 'RUNNING' ? 2000 : false;
    },
  });
}

export function useAuditLogs(params: AuditLogParams) {
  return useQuery({
    queryKey: queryKeys.admin.auditLogs(params),
    queryFn: () => getApiClient().admin.auditLogs(params),
    placeholderData: (previous) => previous,
  });
}

/** Etiquetas de acciones de auditoría en español. */
export const AUDIT_ACTION_LABELS: Record<AuditAction, string> = {
  LOGIN: 'Inicio de sesión',
  ANALYSIS_STARTED: 'Análisis iniciado',
  ANALYSIS_COMPLETED: 'Análisis completado',
  DRAFT_GENERATED: 'Borrador generado',
  DRAFT_EDITED: 'Borrador editado',
  FEEDBACK_ACCEPTED: 'Recomendación aceptada',
  FEEDBACK_CORRECTED: 'Recomendación corregida',
  FEEDBACK_REJECTED: 'Recomendación rechazada',
  DECISION_SUBMITTED: 'Decisión registrada',
  MODEL_RETRAINED: 'Modelo re-entrenado',
  MODEL_ACTIVATED: 'Modelo activado',
  MODEL_ROLLBACK: 'Rollback del modelo',
  USER_CREATED: 'Usuario creado',
  USER_UPDATED: 'Usuario actualizado',
  USER_DELETED: 'Usuario eliminado',
  BATCH_UPLOADED: 'Lote procesado',
};
