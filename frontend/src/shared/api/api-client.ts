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
import type { DashboardApi } from '@/features/dashboard/api/dashboard-api';

/**
 * Contrato único de API del sistema OCPI.
 *
 * Implementaciones:
 *  - HttpApiClient: comunicación real con Django/DRF en /api/v1 (axios).
 *  - MockApiClient: datos simulados en memoria (NEXT_PUBLIC_USE_MOCKS=true).
 *
 * Los componentes NUNCA consumen Axios ni endpoints directamente:
 * siempre pasan por hooks (TanStack Query) que usan esta interfaz.
 */

/**
 * Opciones de idempotencia para POST críticos (hallazgo de reintentos).
 *
 * El backend exige el header `Idempotency-Key` (UUID v4) en POST /decision,
 * /feedback y /batch; un reintento de red con la MISMA clave devuelve la
 * respuesta original (X-Idempotent-Replay: true) sin duplicar la operación.
 * La clave se genera con crypto.randomUUID() en CADA intento de envío del
 * usuario (no por reintento del transport).
 */
export interface IdempotencyOptions {
  idempotencyKey: string;
}

export interface ApiClient {
  auth: {
    login(payload: LoginPayload): Promise<LoginResponse>;
    refresh(refreshToken: string): Promise<RefreshResponse>;
    logout(): Promise<void>;
    me(): Promise<User>;
  };
  exams: {
    list(params?: ExamListParams): Promise<Paginated<ExamSummary>>;
    detail(id: string): Promise<ExamDetail>;
    /** Lanza el análisis de IA (interferencias, Niza, distintividad). */
    startAnalysis(id: string): Promise<{ jobId: string }>;
    /** Estado del job asíncrono (polling cada 2s o SSE/WS futuro). */
    job(jobId: string): Promise<JobStatus>;
    interferences(id: string): Promise<Interference[]>;
    nizaValidation(id: string): Promise<NizaValidation>;
    distinctiveness(id: string): Promise<DistinctivenessResult>;
    powerValidation(id: string): Promise<PowerValidation>;
    powerDocumentUpload(id: string, file: File, note?: string): Promise<void>;
    /** Borrador actual (GET). 404 si aún no se generó. Incluye `isFrozen`. */
    draft(id: string): Promise<DraftDictamen>;
    generateDraft(id: string): Promise<DraftDictamen>;
    updateDraft(id: string, payload: DraftUpdatePayload): Promise<DraftDictamen>;
    /** Human-in-the-loop: aceptar / corregir / rechazar la recomendación. */
    decision(id: string, payload: DecisionPayload, options: IdempotencyOptions): Promise<{ ok: boolean }>;
    /** Retroalimentación para re-entrenamiento con aprendizaje activo. */
    feedback(id: string, payload: FeedbackPayload, options: IdempotencyOptions): Promise<{ ok: boolean }>;
    audit(id: string): Promise<AuditEvent[]>;
  };
  /**
   * Resumen agregado del panel: GET /dashboard/summary (RNF03).
   * El contrato `DashboardApi` vive en features/dashboard/api (import type,
   * sin dependencia de ejecución shared -> feature).
   */
  dashboard: DashboardApi;
  glossary: {
    search(q: string): Promise<NizaGlossaryItem[]>;
  };
  batch: {
    upload(fileNames: string[], options: IdempotencyOptions): Promise<{ batchId: string }>;
    status(batchId: string): Promise<BatchStatus>;
    list(): Promise<BatchStatus[]>;
  };
  admin: {
    retrain(reason?: string): Promise<{ jobId: string }>;
    modelVersions(): Promise<ModelVersion[]>;
    rollback(versionId: string): Promise<ModelVersion>;
    monitoring(): Promise<MonitoringMetrics>;
    auditLogs(params?: AuditLogParams): Promise<Paginated<AuditEvent>>;
  };
  users: {
    list(params?: { page?: number; search?: string }): Promise<Paginated<User>>;
    create(payload: CreateUserPayload): Promise<User>;
    update(id: string, payload: UpdateUserPayload): Promise<User>;
    remove(id: string): Promise<void>;
  };
}
