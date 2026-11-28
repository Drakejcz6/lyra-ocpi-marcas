/**
 * Contrato del endpoint agregado del dashboard (backend Django):
 *
 *   GET /api/v1/dashboard/summary
 *
 * Fuente de verdad: backend/openapi.yaml (componentes DashboardSummary,
 * DashboardWeeklyPoint y DashboardNizaClassPoint). Agregación server-side en
 * SQL con cache Redis de 60 s; reemplaza el cálculo en cliente que iteraba
 * GET /exams (2 000 llamadas HTTP sobre 200 000 expedientes; RNF1/RNF03).
 *
 * NOTA: este endpoint responde envuelto en { data: DashboardSummary } (sobre
 * DashboardSummaryEnvelope); el resto de la API mantiene su shape directo.
 * Se consume vía `useDashboardSummary` (features/dashboard) a través del
 * contrato `DashboardApi` (features/dashboard/api/dashboard-api.ts).
 */

/** Punto de la serie semanal (últimas 12 semanas ISO). */
export interface DashboardWeeklyPoint {
  /** Semana ISO-8601, p. ej. '2025-W01'. */
  week: string;
  /** Solicitudes presentadas esa semana (filed_at). */
  count: number;
}

/** Punto del top de clases de Niza (top 10 por número de exámenes). */
export interface DashboardNizaClassPoint {
  /** Clase de Niza (1-45). */
  class: number;
  /** Exámenes en esa clase. */
  count: number;
}

/** Resumen agregado del panel del examinador (calculado en SQL, cache 60 s). */
export interface DashboardSummary {
  /** Exámenes PENDING + QUEUED ("en cola o sin iniciar"). */
  totalPending: number;
  /** Exámenes IN_ANALYSIS (jobs de IA en ejecución). */
  totalInAnalysis: number;
  /** Exámenes con confianza IA < 70% (revisión humana obligatoria). */
  totalLowConfidence: number;
  /**
   * Tiempo promedio de resolución en SEGUNDOS: promedio sobre exámenes
   * resueltos (APPROVED/REJECTED/OBSERVED) de (última decisión − creación);
   * 0 cuando no hay resueltos.
   */
  avgResolutionTimeSeconds: number;
  /** Últimas 12 semanas (actual incluida); con actividad se rellena a 12 puntos. */
  weeklySeries: DashboardWeeklyPoint[];
  /** Top 10 clases de Niza por exámenes (count desc, clase asc). */
  byNizaClass: DashboardNizaClassPoint[];
  /** Momento de cálculo del resumen (ISO8601); viaja dentro del cache. */
  lastUpdated: string;
}

/** Sobre de respuesta del endpoint del dashboard. */
export interface DashboardSummaryEnvelope {
  data: DashboardSummary;
}
