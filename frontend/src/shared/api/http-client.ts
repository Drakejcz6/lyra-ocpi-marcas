/**
 * HttpApiClient: implementación real contra Django/DRF en /api/v1.
 * - Axios con interceptores: inyección de Bearer JWT y refresco automático en 401.
 * - Errores normalizados a ApiError con formato {code, message, details?}.
 * - Normaliza escalas del backend (0.0-1.0 -> 0-100) en la salida, para que
 *   todos los componentes consuman una sola convención sin conocer la
 *   inconsistencia del backend (ver bloque "Normalización de escalas").
 *
 * Los tokens se mantienen en memoria (token-store), nunca en localStorage.
 *
 * Content-Type (fix 2026-11 del 415 en POST /documents):
 *   NO se setea `application/json` a nivel de instancia. Axios lo infiere
 *   del body:
 *     - objeto/array  -> application/json
 *     - FormData      -> multipart/form-data; boundary=...
 *     - URLSearchParams -> application/x-www-form-urlencoded
 *   Setear el header global hacía que `FormData` se enviara como JSON y DRF
 *   devolviera 415 (Unsupported Media Type) en POST /documents. Como
 *   defensa extra, el interceptor de request BORRA el `Content-Type` cuando
 *   el body es FormData, para sobrevivir a futuros interceptores que lo
 *   vuelvan a setear.
 */
import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';
import { ApiError } from '@/shared/api/api-error';
import type { ApiClient, IdempotencyOptions } from '@/shared/api/api-client';
import { createHttpDashboardApi } from '@/features/dashboard/api/dashboard-api';
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from '@/shared/api/token-store';
import { env } from '@/shared/config/env';
import type {
  AuditEvent,
  AuditLogParams,
  BatchStatus,
  CreateUserPayload,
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

// =============================================================================
// Normalización de escalas
// =============================================================================
//
// El backend usa escalas mixtas:
//   - Exam.ai_confidence, NizaValidation.overallConfidence,
//     DistinctivenessResult.confidence, DraftDictamen.confidence,
//     PowerValidation.ocrConfidence, NizaItem.confidence   -> 0.0-1.0
//   - Interference.score                                   -> 0-100
//
// `ScoreBadge`, `ConfidenceBanner` y la lógica de umbrales del frontend
// asumen 0-100. Sin normalizar, un aiConfidence=0.87 se mostraba como
// "0.87%" con tono rojo, y el banner decía "Revisión humana obligatoria"
// cuando la confianza real era del 87 %.
//
// Regla: cualquier valor ≤1 se interpreta como escala 0-1.0 y se convierte
// a 0-100. Valores >1 se asumen ya en 0-100 y pasan sin cambios. La regla
// es idempotente (normalizar dos veces da el mismo resultado) y defensiva
// ante endpoints nuevos que olviden dividir por 100.

const pct = (v: number | null | undefined): number | null => {
  if (v === null || v === undefined) return null;
  return v <= 1 ? Math.round(v * 100 * 100) / 100 : v;
};

const pctReq = (v: number): number => pct(v) ?? 0;

const normalizeExam = <T extends { aiConfidence: number | null }>(exam: T): T => ({
  ...exam,
  aiConfidence: pct(exam.aiConfidence),
});

const normalizeNiza = (n: NizaValidation): NizaValidation => ({
  ...n,
  overallConfidence: pctReq(n.overallConfidence),
  items: n.items.map((i) => ({ ...i, confidence: pctReq(i.confidence) })),
});

const normalizeDistinctiveness = (d: DistinctivenessResult): DistinctivenessResult => ({
  ...d,
  confidence: pctReq(d.confidence),
});

const normalizePower = (p: PowerValidation): PowerValidation => ({
  ...p,
  ocrConfidence: pctReq(p.ocrConfidence),
});

const normalizeDraft = (d: DraftDictamen): DraftDictamen => ({
  ...d,
  confidence: pctReq(d.confidence),
});

// =============================================================================
// Cliente Axios
// =============================================================================

/** True solo en runtime con FormData (navegador/SSR que la soporte). */
function isFormData(value: unknown): value is FormData {
  return typeof FormData !== 'undefined' && value instanceof FormData;
}

function buildClient(): AxiosInstance {
  const instance = axios.create({
    baseURL: env.apiUrl,
    timeout: 30000,
    // NO setear Content-Type aquí: axios lo infiere del body.
    // Si lo forzáramos a 'application/json', las subidas con FormData
    // se enviarían como JSON y DRF respondería 415 (Unsupported Media Type).
    // Ver docstring del módulo y `powerDocumentUpload`.
  });

  instance.interceptors.request.use((config: InternalAxiosRequestConfig) => {
    const token = getAccessToken();
    if (token) {
      config.headers.set('Authorization', `Bearer ${token}`);
    }
    // Defensa: si el body es FormData, eliminar cualquier Content-Type
    // que un interceptor previo o una config por-request haya puesto,
    // para que axios añada `multipart/form-data; boundary=...` con el
    // boundary correcto.
    if (isFormData(config.data)) {
      config.headers.delete('Content-Type');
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
        const { data } = await http.get<Paginated<ExamSummary>>(
          `/exams${toQuery(params as unknown as Record<string, unknown>)}`,
        );
        return { ...data, results: data.results.map(normalizeExam) };
      },
      async detail(id: string): Promise<ExamDetail> {
        const { data } = await http.get<ExamDetail>(`/exams/${id}`);
        return normalizeExam(data);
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
        // Interference.score ya viene en 0-100 desde el backend
        // (_cosine * 100.0), no se normaliza.
        const { data } = await http.get<Interference[]>(`/exams/${id}/interferences`);
        return data;
      },
      async nizaValidation(id: string): Promise<NizaValidation> {
        const { data } = await http.get<NizaValidation>(`/exams/${id}/niza-validation`);
        return normalizeNiza(data);
      },
      async distinctiveness(id: string): Promise<DistinctivenessResult> {
        const { data } = await http.get<DistinctivenessResult>(`/exams/${id}/distinctiveness`);
        return normalizeDistinctiveness(data);
      },
      async powerValidation(id: string): Promise<PowerValidation> {
        // La ruta `documents/power` se resuelve ahora a ExamPowerValidationView
        // gracias al reorden de includes en config/urls.py (specific-first).
        const { data } = await http.get<PowerValidation>(`/exams/${id}/documents/power`);
        return normalizePower(data);
      },
      async powerDocumentUpload(id: string, file: File, note?: string): Promise<void> {
        // multipart/form-data: NO seteamos Content-Type manualmente. El
        // interceptor de request borra el header si por alguna razón viene
        // seteado, y axios añade `multipart/form-data; boundary=...` con el
        // boundary correcto. Forzarlo manualmente sin boundary rompe la
        // petición con 415 (Unsupported Media Type).
        const form = new FormData();
        form.append('file', file);
        form.append('doc_type', 'POWER');
        if (note) form.append('note', note);
        await http.post(`/exams/${id}/documents`, form);
      },
      async draft(id: string): Promise<DraftDictamen> {
        const { data } = await http.get<DraftDictamen>(`/exams/${id}/draft`);
        return normalizeDraft(data);
      },
      async generateDraft(id: string): Promise<DraftDictamen> {
        const { data } = await http.post<DraftDictamen>(`/exams/${id}/draft`);
        return normalizeDraft(data);
      },
      async updateDraft(id: string, payload: DraftUpdatePayload): Promise<DraftDictamen> {
        const { data } = await http.patch<DraftDictamen>(`/exams/${id}/draft`, payload);
        return normalizeDraft(data);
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

    // Endpoint agregado del panel (RNF03): UNA llamada a /dashboard/summary.
    dashboard: createHttpDashboardApi(http),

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
        const { data } = await http.get<Paginated<AuditEvent>>(
          `/admin/audit-logs${toQuery(params as unknown as Record<string, unknown>)}`,
        );
        return data;
      },
    },

    users: {
      async list(params: { page?: number; search?: string } = {}): Promise<Paginated<User>> {
        const { data } = await http.get<Paginated<User>>(
          `/users${toQuery(params as Record<string, unknown>)}`,
        );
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