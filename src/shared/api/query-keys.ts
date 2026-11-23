/**
 * Claves de caché de TanStack Query, centralizadas para evitar colisiones
 * y permitir invalidaciones precisas por dominio.
 */
import type { AuditLogParams, ExamListParams } from '@/shared/types';

export const queryKeys = {
  auth: {
    me: ['auth', 'me'] as const,
  },
  dashboard: {
    metrics: ['dashboard', 'metrics'] as const,
  },
  exams: {
    all: ['exams'] as const,
    list: (params?: ExamListParams) => ['exams', 'list', params ?? {}] as const,
    detail: (id: string) => ['exams', 'detail', id] as const,
    interferences: (id: string) => ['exams', 'interferences', id] as const,
    niza: (id: string) => ['exams', 'niza', id] as const,
    distinctiveness: (id: string) => ['exams', 'distinctiveness', id] as const,
    power: (id: string) => ['exams', 'power', id] as const,
    draft: (id: string) => ['exams', 'draft', id] as const,
    audit: (id: string) => ['exams', 'audit', id] as const,
  },
  jobs: {
    status: (jobId: string) => ['jobs', jobId] as const,
  },
  glossary: {
    search: (q: string) => ['glossary', q] as const,
  },
  batch: {
    all: ['batch'] as const,
    list: ['batch', 'list'] as const,
    status: (id: string) => ['batch', 'status', id] as const,
  },
  admin: {
    monitoring: ['admin', 'monitoring'] as const,
    modelVersions: ['admin', 'model-versions'] as const,
    auditLogs: (params?: AuditLogParams) => ['admin', 'audit-logs', params ?? {}] as const,
    retrainJob: (jobId: string) => ['admin', 'retrain', jobId] as const,
  },
  users: {
    list: (params?: { page?: number; search?: string }) => ['users', 'list', params ?? {}] as const,
  },
} as const;
