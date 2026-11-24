/**
 * HttpApiClient: implementación real contra Django/DRF en /api/v1.
 * - Axios con interceptores: inyección de Bearer JWT y refresco automático en 401.
 * - Errores normalizados a ApiError con formato {code, message, details?}.
 *
 * Los tokens se mantienen en memoria (token-store), nunca en localStorage.
 */
import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';
import { ApiError } from '@/shared/api/api-error';
import type { ApiClient, IdempotencyOptions } from '@/shared/api/api-client';
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/shared/api/token-store';
import { env } from '@/shared/config/env';
import type {
  AuditEvent,
  AuditLogParams,
  BatchStatus,
  CreateUserPayload,
  DashboardMetrics,
  DecisionPayload,
  DraftDictamen,
  DraftUpdatePayload,
  DistinctivenessResult,
  ExamDetail,
  ExamListParams,
  ExamSummary,
  FeedbackPayload,
  Interference,
  JobStatus,
  LoginPayload,
  LoginResponse,
  MonitoringMetrics,
  ModelVersion,
  NizaGlossaryItem,
  NizaValidation,
  Paginated,
  PowerValidation,
  RefreshResponse,
  UpdateUserPayload,
  User,
} from '@/shared/types';

/** Formato de error del backend: {code, message, details?}. */
interface BackendError {
  code?: string;
  message?: string;
  detail?: string;
  details?: unknown;
}

function buildClient(): AxiosInstance {
  const instance = axios.create({
    baseURL: env.apiUrl,
    timeout: 30000,
    headers: { 'Content-Type': 'application/json' },
  });

  instance.interceptors.request.use((config: InternalAxiosRequestConfig) => {
    const token = getAccessToken();
    if (token) {
      config.headers.set('Authorization', `Bearer ${token}`);
    }
    return config;
  });

  instance.interceptors.response.use(
    (response) => response,
    async (error: AxiosError<BackendError>) => {
      const config = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
      const status = error.response?.status;
      const data = error.response?.data;

      if (status === 401 && config && !config._retried) {
        config._retried = true;
        try {
          const refresh = getRefreshToken();
          if (refresh) {
            const { data: refreshed } = await axios.post<RefreshResponse>(
              `${env.apiUrl}/auth/refresh`,
              { refresh },
              { headers: { 'Content-Type': 'application/json' } },
            );
            setTokens(refreshed.access);
            return instance.request(config);
          }
        } catch {
          // refresco fallido: sesión inválida
        }
        clearTokens();
        if (typeof window !== 'undefined') {
          window.location.hash = '#/login';
        }
      }

      const codeByStatus: Record<number, ApiError['code']> = {
        400: 'VALIDATION',
        401: 'UNAUTHORIZED',
        403: 'FORBIDDEN',
        404: 'NOT_FOUND',
        409: 'CONFLICT',
        422: 'VALIDATION',
      };
      throw new ApiError(
        codeByStatus[status ?? 500] ?? (status ? 'SERVER' : 'NETWORK'),
        data?.message ?? data?.detail ?? mensajeDeRed(status),
        status,
        data?.details ?? data,
      );
    },
  );

  return instance;
}

function mensajeDeRed(status?: number): string {
  if (!status) return 'No se pudo conectar con el servidor. Verifique la red e intente nuevamente.';
  if (status >= 500) return 'Error interno del servidor. Contacte al administrador.';
  return 'Solicitud rechazada por el servidor.';
}

/** Convierte parámetros tipo camelCase a query string manteniendo el contrato. */
function toQuery(params?: Record<string, unknown>): string {
  if (!params) return '';
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

export function createHttpApiClient(): ApiClient {
  const http = buildClient();

  return {
    auth: {
      async login(payload: LoginPayload): Promise<LoginResponse> {
        const { data } = await http.post<LoginResponse>('/auth/login', payload);
        return data;
      },
      async refresh(refreshToken: string): Promise<RefreshResponse> {
        const { data } = await http.post<RefreshResponse>('/auth/refresh', { refresh: refreshToken });
        return data;
      },
      async logout(): Promise<void> {
        await http.post('/auth/logout');
      },
      async me(): Promise<User> {
        const { data } = await http.get<User>('/me');
        return data;
      },
    },

    exams: {
      async list(params: ExamListParams = {}): Promise<Paginated<ExamSummary>> {
        const { data } = await http.get<Paginated<ExamSummary>>(`/exams${toQuery(params as unknown as Record<string, unknown>)}`);
        return data;
      },
      async detail(id: string): Promise<ExamDetail> {
        const { data } = await http.get<ExamDetail>(`/exams/${id}`);
        return data;
      },
      async startAnalysis(id: string): Promise<{ jobId: string }> {
        const { data } = await http.post<{ jobId: string }>(`/exams/${id}/analysis`);
        return data;
      },
      async job(jobId: string): Promise<JobStatus> {
        const { data } = await http.get<JobStatus>(`/jobs/${jobId}`);
        return data;
      },
      async interferences(id: string): Promise<Interference[]> {
        const { data } = await http.get<Interference[]>(`/exams/${id}/interferences`);
        return data;
      },
      async nizaValidation(id: string): Promise<NizaValidation> {
        const { data } = await http.get<NizaValidation>(`/exams/${id}/niza-validation`);
        return data;
      },
      async distinctiveness(id: string): Promise<DistinctivenessResult> {
        const { data } = await http.get<DistinctivenessResult>(`/exams/${id}/distinctiveness`);
        return data;
      },
      async powerValidation(id: string): Promise<PowerValidation> {
        const { data } = await http.get<PowerValidation>(`/exams/${id}/documents/power`);
        return data;
      },
      async generateDraft(id: string): Promise<DraftDictamen> {
        const { data } = await http.post<DraftDictamen>(`/exams/${id}/draft`);
        return data;
      },
      async updateDraft(id: string, payload: DraftUpdatePayload): Promise<DraftDictamen> {
        const { data } = await http.patch<DraftDictamen>(`/exams/${id}/draft`, payload);
        return data;
      },
      async decision(
        id: string,
        payload: DecisionPayload,
        options: IdempotencyOptions,
      ): Promise<{ ok: boolean }> {
        const { data } = await http.post<{ ok: boolean }>(`/exams/${id}/decision`, payload, {
          headers: { 'Idempotency-Key': options.idempotencyKey },
        });
        return data;
      },
      async feedback(
        id: string,
        payload: FeedbackPayload,
        options: IdempotencyOptions,
      ): Promise<{ ok: boolean }> {
        const { data } = await http.post<{ ok: boolean }>(`/exams/${id}/feedback`, payload, {
          headers: { 'Idempotency-Key': options.idempotencyKey },
        });
        return data;
      },
      async audit(id: string): Promise<AuditEvent[]> {
        const { data } = await http.get<AuditEvent[]>(`/exams/${id}/audit`);
        return data;
      },
    },

    dashboard: {
      // TODO(backend): si Django expone GET /dashboard, reemplazar por el endpoint dedicado.
      async metrics(): Promise<DashboardMetrics> {
        const examsPage = await http.get<Paginated<ExamSummary>>(`/exams${toQuery({ page: 1, pageSize: 200 })}`);
        const results = examsPage.data.results;
        const pending = results.filter((e) => e.status === 'PENDING' || e.status === 'QUEUED').length;
        const inAnalysis = results.filter((e) => e.status === 'IN_ANALYSIS').length;
        const lowConfidence = results.filter((e) => e.aiConfidence !== null && e.aiConfidence < 70).length;
        return { pending, inAnalysis, lowConfidence, avgProcessingTimeDays: 0, weekly: [] };
      },
    },

    glossary: {
      async search(q: string): Promise<NizaGlossaryItem[]> {
        const { data } = await http.get<NizaGlossaryItem[]>(`/glossary/niza${toQuery({ q })}`);
        return data;
      },
    },

    batch: {
      async upload(fileNames: string[], options: IdempotencyOptions): Promise<{ batchId: string }> {
        // TODO(backend): enviar multipart/form-data con los archivos reales.
        const { data } = await http.post<{ batchId: string }>('/batch', { files: fileNames }, {
          headers: { 'Idempotency-Key': options.idempotencyKey },
        });
        return data;
      },
      async status(batchId: string): Promise<BatchStatus> {
        const { data } = await http.get<BatchStatus>(`/batch/${batchId}`);
        return data;
      },
      async list(): Promise<BatchStatus[]> {
        const { data } = await http.get<BatchStatus[]>('/batch');
        return data;
      },
    },

    admin: {
      async retrain(reason?: string): Promise<{ jobId: string }> {
        const { data } = await http.post<{ jobId: string }>('/admin/retrain', { reason });
        return data;
      },
      async modelVersions(): Promise<ModelVersion[]> {
        const { data } = await http.get<ModelVersion[]>('/admin/model-versions');
        return data;
      },
      async rollback(versionId: string): Promise<ModelVersion> {
        const { data } = await http.post<ModelVersion>(`/admin/model-versions/${versionId}/rollback`);
        return data;
      },
      async monitoring(): Promise<MonitoringMetrics> {
        const { data } = await http.get<MonitoringMetrics>('/admin/monitoring');
        return data;
      },
      async auditLogs(params: AuditLogParams = {}): Promise<Paginated<AuditEvent>> {
        const { data } = await http.get<Paginated<AuditEvent>>(`/admin/audit-logs${toQuery(params as unknown as Record<string, unknown>)}`);
        return data;
      },
    },

    users: {
      async list(params: { page?: number; search?: string } = {}): Promise<Paginated<User>> {
        const { data } = await http.get<Paginated<User>>(`/users${toQuery(params as Record<string, unknown>)}`);
        return data;
      },
      async create(payload: CreateUserPayload): Promise<User> {
        const { data } = await http.post<User>('/users', payload);
        return data;
      },
      async update(id: string, payload: UpdateUserPayload): Promise<User> {
        const { data } = await http.patch<User>(`/users/${id}`, payload);
        return data;
      },
      async remove(id: string): Promise<void> {
        await http.delete(`/users/${id}`);
      },
    },
  };
}
