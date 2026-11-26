/**
 * Tipos del dominio OCPI - Sistema de Examen Sustantivo de Marcas.
 * Contrato compartido entre frontend y backend Django/DRF en /api/v1.
 */

/* ---------------------------------- Auth ---------------------------------- */

export type Role = 'EXAMINER' | 'SUPERVISOR' | 'ADMIN';

export interface User {
  id: string;
  username: string;
  firstName: string;
  lastName: string;
  email: string;
  role: Role;
  isActive: boolean;
  lastLoginAt: string | null;
  createdAt: string;
}

export interface LoginPayload {
  username: string;
  password: string;
}

export interface LoginResponse {
  access: string;
  refresh?: string;
  user: User;
}

export interface RefreshResponse {
  access: string;
}

export interface CreateUserPayload {
  username: string;
  firstName: string;
  lastName: string;
  email: string;
  role: Role;
  password?: string;
  isActive?: boolean;
}

export interface UpdateUserPayload extends Partial<CreateUserPayload> {
  id: string;
}

/* -------------------------------- Exámenes -------------------------------- */

export type ExamStatus =
  | 'PENDING'
  | 'QUEUED'
  | 'IN_ANALYSIS'
  | 'AI_COMPLETED'
  | 'IN_REVIEW'
  | 'APPROVED'
  | 'REJECTED'
  | 'OBSERVED';

export type TrademarkSignType = 'WORD' | 'FIGURATIVE' | 'MIXED' | 'THREE_D' | 'SOUND';

export interface TrademarkSign {
  name: string;
  type: TrademarkSignType;
  figurativeUrl: string | null;
  description: string;
}

export interface Applicant {
  name: string;
  taxId: string;
  address: string;
  country: string;
  phone?: string;
  email?: string;
}

export interface Representative {
  name: string;
  documentId: string;
  firm: string;
  powerNumber: string;
  powerDate: string;
}

export interface ExamProduct {
  term: string;
  nizaClass: number;
}

export interface ExamStatusEvent {
  status: ExamStatus;
  timestamp: string;
  actor: string;
  note?: string;
}

export interface ExamSummary {
  id: string;
  fileNumber: string;
  trademarkName: string;
  signType: TrademarkSignType;
  applicantName: string;
  nizaClass: number;
  status: ExamStatus;
  /** Confianza global de la IA (0-100). null si aún no se ha analizado. */
  aiConfidence: number | null;
  filedAt: string;
  updatedAt: string;
  assignedTo: string | null;
}

export interface ExamDetail extends ExamSummary {
  sign: TrademarkSign;
  applicant: Applicant;
  representative: Representative | null;
  products: ExamProduct[];
  notes: string | null;
  lastAnalysisAt: string | null;
  history: ExamStatusEvent[];
}

export type ConfidenceBucket = 'all' | 'low' | 'medium' | 'high';

export interface ExamListParams {
  status?: ExamStatus;
  search?: string;
  nizaClass?: number;
  confidence?: ConfidenceBucket;
  dateFrom?: string;
  page?: number;
  pageSize?: number;
  /** Campo de orden, con prefijo '-' para descendente. Ej: '-filedAt' */
  ordering?: string;
}

/* ---------------------------- Interferencias ------------------------------ */

export type SimilarityType = 'VISUAL' | 'PHONETIC' | 'SEMANTIC' | 'CONCEPTUAL';

export type InterferenceSource = 'NATIONAL' | 'INTERNATIONAL';

export interface Interference {
  id: string;
  trademarkName: string;
  holder: string;
  nizaClass: number;
  similarityTypes: SimilarityType[];
  /** Score global de similitud (0-100). */
  score: number;
  explanation: string;
  source: InterferenceSource;
  registrationNumber?: string;
  /** URL de comparación visual (mock: data URI) si aplica. */
  visualSimilarityUrl: string | null;
}

/* --------------------------- Validación Niza ------------------------------ */

export interface NizaItem {
  id: string;
  term: string;
  currentClass: number;
  suggestedClass: number;
  confidence: number;
  isValid: boolean;
  observation?: string;
}

export interface NizaValidation {
  items: NizaItem[];
  overallConfidence: number;
  allValid: boolean;
  summary: string;
}

/* ---------------------------- Distintividad ------------------------------- */

export type DistinctivenessLevel = 'HIGH' | 'MEDIUM' | 'LOW' | 'NONE';

export interface DistinctivenessResult {
  level: DistinctivenessLevel;
  isGeneric: boolean;
  isDescriptive: boolean;
  isLackingDistinctiveness: boolean;
  confidence: number;
  explanation: string;
  normativeReference: string;
  suggestions: string[];
}

/* ------------------------- Documentación / Poder -------------------------- */

export type PowerIssueSeverity = 'ERROR' | 'WARNING';

export interface PowerIssue {
  field: string;
  message: string;
  severity: PowerIssueSeverity;
}

/** Coordenadas en porcentaje (0-100) sobre el documento. */
export interface OcrBoundingBox {
  field: string;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
  confidence: number;
}

export interface PowerValidationFields {
  holderName: string;
  representativeName: string;
  powerNumber: string;
  powerDate: string;
  validUntil: string | null;
}

export interface PowerValidation {
  documentName: string;
  documentUrl: string;
  ocrText: string;
  fields: PowerValidationFields;
  issues: PowerIssue[];
  boundingBoxes: OcrBoundingBox[];
  ocrConfidence: number;
}

/* ------------------------------- Dictamen --------------------------------- */

export type DictamenRecommendation = 'APPROVE' | 'REJECT' | 'OBSERVE';

export interface DraftDictamen {
  id: string;
  examId: string;
  version: number;
  confidence: number;
  conclusion: string;
  legalBasis: string[];
  analysis: string;
  recommendation: DictamenRecommendation;
  generatedAt: string;
  editedAt: string | null;
  editedBy: string | null;
  /** Hallazgo P2.11: true tras decisión terminal (ACCEPT/REJECT) — edición bloqueada (409 DRAFT_LOCKED). */
  isFrozen: boolean;
}

export interface DraftUpdatePayload {
  conclusion?: string;
  legalBasis?: string[];
  analysis?: string;
  recommendation?: DictamenRecommendation;
}

/* --------------------- Decisiones y Human-in-the-loop --------------------- */

export type DecisionType = 'accept' | 'correct' | 'reject';

export interface DecisionPayload {
  decision: DecisionType;
  justification?: string;
  correctedData?: Record<string, unknown>;
}

export interface FeedbackPayload {
  decision: DecisionType;
  justification?: string;
  aiOutput: Record<string, unknown>;
  humanDecision: Record<string, unknown>;
}

/* -------------------------------- Auditoría ------------------------------- */

export type AuditAction =
  | 'LOGIN'
  | 'ANALYSIS_STARTED'
  | 'ANALYSIS_COMPLETED'
  | 'DRAFT_GENERATED'
  | 'DRAFT_EDITED'
  | 'FEEDBACK_ACCEPTED'
  | 'FEEDBACK_CORRECTED'
  | 'FEEDBACK_REJECTED'
  | 'DECISION_SUBMITTED'
  | 'MODEL_RETRAINED'
  | 'MODEL_ACTIVATED'
  | 'MODEL_ROLLBACK'
  | 'USER_CREATED'
  | 'USER_UPDATED'
  | 'USER_DELETED'
  | 'BATCH_UPLOADED';

export interface AuditEvent {
  id: string;
  timestamp: string;
  actor: string;
  actorRole: Role;
  action: AuditAction;
  target: string;
  details?: string;
}

/* ---------------------------------- Jobs ---------------------------------- */

export type JobState = 'QUEUED' | 'RUNNING' | 'DONE' | 'FAILED';

export interface JobStatus {
  jobId: string;
  status: JobState;
  /** Progreso 0-100. */
  progress: number;
  stage?: string;
  result?: { examId: string; aiConfidence: number } | null;
  error?: string | null;
}

/* -------------------------------- Admin ----------------------------------- */

export type ModelVersionStatus = 'ACTIVE' | 'SHADOW' | 'ARCHIVED';

export interface ModelMetrics {
  precision: number;
  recall: number;
  f1: number;
  accuracy: number;
}

export interface ModelVersion {
  id: string;
  version: string;
  trainedAt: string;
  trainedBy: string;
  status: ModelVersionStatus;
  metrics: ModelMetrics;
  notes: string;
}

export interface MonitoringPoint {
  version: string;
  precision: number;
  recall: number;
  f1: number;
}

export interface AcceptancePoint {
  month: string;
  rate: number;
}

export interface DriftIndicator {
  metric: string;
  value: number;
  threshold: number;
  unit: string;
  flagged: boolean;
}

export interface MonitoringMetrics {
  byVersion: MonitoringPoint[];
  acceptanceRate: AcceptancePoint[];
  lowConfidenceCases: number;
  avgProcessingTimeDays: number;
  interferencesPerExam: number;
  drift: DriftIndicator[];
  generatedAt: string;
}

export interface AuditLogParams {
  page?: number;
  pageSize?: number;
  action?: AuditAction;
}

/* ------------------------------- Lotes (batch) ----------------------------- */

export type BatchState = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
export type BatchItemState = 'QUEUED' | 'PROCESSING' | 'DONE' | 'FAILED';

export interface BatchItem {
  id: string;
  fileName: string;
  status: BatchItemState;
  examId: string | null;
  confidence: number | null;
  error: string | null;
}

export interface BatchStatus {
  id: string;
  total: number;
  processed: number;
  failed: number;
  status: BatchState;
  createdAt: string;
  items: BatchItem[];
}

/* ------------------------------ Glosario Niza ------------------------------ */

export interface NizaGlossaryItem {
  term: string;
  nizaClass: number;
  classDescription: string;
  synonyms: string[];
}

/* --------------------------- Dashboard (agregado) -------------------------- */

/**
 * Tipos del endpoint agregado del panel: GET /api/v1/dashboard/summary.
 * Fuente de verdad: backend/openapi.yaml (DashboardSummary y afines), en
 * src/shared/types/dashboard.ts.
 */
export * from './dashboard';

/* ------------------------------ Errores API -------------------------------- */

export type ApiErrorCode =
  | 'UNAUTHORIZED'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'VALIDATION'
  | 'CONFLICT'
  /** Contenido subido fuera de la lista blanca o incoherente con su MIME/extensión (magic bytes, P2.3). */
  | 'INVALID_FILE_TYPE'
  | 'SERVER'
  | 'NETWORK'
  | 'UNKNOWN';

export interface ApiErrorShape {
  code: ApiErrorCode;
  message: string;
  details?: unknown;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
