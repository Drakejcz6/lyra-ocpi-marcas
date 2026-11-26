/**
 * Contrato y fábricas del cliente del endpoint agregado del dashboard:
 *
 *   GET /api/v1/dashboard/summary -> { data: DashboardSummary }
 *
 * El contrato (`DashboardApi`) es propiedad de este feature; `api-client.ts`
 * lo agrega como tipo y el Adapter (`src/shared/api/index.ts`) decide la
 * implementación según `NEXT_PUBLIC_USE_MOCKS`:
 *  - HttpApiClient: GET /dashboard/summary y desenvuelve el sobre `{ data }`.
 *  - MockApiClient: agrega en memoria con `buildSummaryFromExams`, reflejo
 *    exacto de la semántica del selector Django (apps/dashboard/selectors.py).
 *
 * RNF03: UNA sola llamada HTTP (<= 12 + 10 cubos agregados) sustituye a la
 * antigua iteración sobre GET /exams (~2 000 peticiones con 200 000
 * expedientes) que violaba RNF1 y RNF03.
 */
import type { AxiosInstance } from 'axios';
import type {
  DashboardSummary,
  DashboardSummaryEnvelope,
  DashboardWeeklyPoint,
  ExamSummary,
} from '@/shared/types';

/** Ventana de la serie semanal (WEEKS_IN_SERIES del backend). */
const WEEKS_IN_SERIES = 12;
/** Top de clases de Niza (NIZA_CLASS_TOP del backend). */
const NIZA_CLASS_TOP = 10;
/** Umbral de baja confianza (CONFIDENCE_LOW_THRESHOLD del backend). */
const LOW_CONFIDENCE_THRESHOLD = 70;

/** Estados que cuentan como resueltos para el tiempo promedio (backend). */
const RESOLVED_STATUSES: readonly string[] = ['APPROVED', 'REJECTED', 'OBSERVED'];

/**
 * Cliente del dashboard. La interfaz vive en el feature porque el contrato es
 * del dominio; `api-client.ts` la importa como `type` (sin dependencia de
 * ejecución) y ambas implementaciones deben satisfacerla.
 */
export interface DashboardApi {
  /**
   * Resumen agregado del panel. Backend: cache Redis de 60 s invalidada al
   * cambiar el estado de un examen; frontend: staleTime de 60 s para que un
   * refetch dentro de la ventana no repita la consulta.
   */
  getSummary(): Promise<DashboardSummary>;
}

/* ------------------- agregador puro (implementación mock) ------------------ */

/** Clave de semana ISO-8601 "YYYY-Wxx" para un instante dado. */
function isoWeekKey(instant: Date): string {
  const date = new Date(Date.UTC(instant.getFullYear(), instant.getMonth(), instant.getDate()));
  const isoDay = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - isoDay);
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  const week = Math.ceil(((date.getTime() - yearStart.getTime()) / 86_400_000 + 1) / 7);
  return `${date.getUTCFullYear()}-W${String(week).padStart(2, '0')}`;
}

/** Lunes (00:00) de la semana ISO a la que pertenece el instante. */
function startOfIsoWeek(instant: Date): Date {
  const date = new Date(instant);
  const daysFromMonday = (date.getDay() + 6) % 7;
  date.setDate(date.getDate() - daysFromMonday);
  date.setHours(0, 0, 0, 0);
  return date;
}

/**
 * Agregación en memoria con la MISMA semántica que el selector Django:
 *  - totalPending: PENDING + QUEUED.
 *  - totalInAnalysis: IN_ANALYSIS.
 *  - totalLowConfidence: aiConfidence < 70 (null excluido).
 *  - avgResolutionTimeSeconds: promedio sobre resueltos de
 *    (updatedAt − filedAt); 0 si no hay resueltos.
 *  - weeklySeries: últimas 12 semanas ISO (actual incluida); si hay actividad
 *    en la ventana se rellenan las semanas sin datos con 0; si no hay
 *    ninguna, la serie es vacía.
 *  - byNizaClass: top 10 por exámenes (count desc, clase asc para desempate).
 *
 * Función pura y exportada: punto de teste unitario sin montar el cliente.
 */
export function buildSummaryFromExams(exams: ExamSummary[], now: Date = new Date()): DashboardSummary {
  const totalPending = exams.filter((e) => e.status === 'PENDING' || e.status === 'QUEUED').length;
  const totalInAnalysis = exams.filter((e) => e.status === 'IN_ANALYSIS').length;
  const totalLowConfidence = exams.filter(
    (e) => e.aiConfidence !== null && e.aiConfidence < LOW_CONFIDENCE_THRESHOLD,
  ).length;

  const resolved = exams.filter((e) => RESOLVED_STATUSES.includes(e.status));
  const avgResolutionTimeSeconds =
    resolved.length === 0
      ? 0
      : resolved.reduce(
          (acc, e) =>
            acc + Math.max(0, new Date(e.updatedAt).getTime() - new Date(e.filedAt).getTime()) / 1000,
          0,
        ) / resolved.length;

  const weekCounts = new Map<string, number>();
  for (const exam of exams) {
    const key = isoWeekKey(new Date(exam.filedAt));
    weekCounts.set(key, (weekCounts.get(key) ?? 0) + 1);
  }
  const monday = startOfIsoWeek(now);
  const window: DashboardWeeklyPoint[] = [];
  for (let offset = WEEKS_IN_SERIES - 1; offset >= 0; offset -= 1) {
    const weekStart = new Date(monday);
    weekStart.setDate(weekStart.getDate() - offset * 7);
    const key = isoWeekKey(weekStart);
    window.push({ week: key, count: weekCounts.get(key) ?? 0 });
  }
  const weeklySeries = window.some((point) => point.count > 0) ? window : [];

  const classCounts = new Map<number, number>();
  for (const exam of exams) {
    classCounts.set(exam.nizaClass, (classCounts.get(exam.nizaClass) ?? 0) + 1);
  }
  const byNizaClass = [...classCounts.entries()]
    .map(([klass, count]) => ({ class: klass, count }))
    .sort((a, b) => b.count - a.count || a.class - b.class)
    .slice(0, NIZA_CLASS_TOP);

  return {
    totalPending,
    totalInAnalysis,
    totalLowConfidence,
    avgResolutionTimeSeconds,
    weeklySeries,
    byNizaClass,
    lastUpdated: now.toISOString(),
  };
}

/* ----------------- implementación HTTP (HttpApiClient) --------------------- */

/**
 * Implementación real contra Django/DRF: una petición a /dashboard/summary
 * desenvolviendo el sobre `{ data: DashboardSummary }` (único endpoint de la
 * API que responde envuelto; el resto mantiene su shape directo).
 */
export function createHttpDashboardApi(http: AxiosInstance): DashboardApi {
  return {
    async getSummary(): Promise<DashboardSummary> {
      const { data } = await http.get<DashboardSummaryEnvelope>('/dashboard/summary');
      return data.data;
    },
  };
}
