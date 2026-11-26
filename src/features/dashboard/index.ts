/** Barrel del módulo dashboard: página del panel, hook de resumen y contrato API. */
export { DashboardPage } from './components/dashboard-page';
export { useDashboardSummary } from './hooks/use-dashboard-summary';
export { buildSummaryFromExams, createHttpDashboardApi } from './api/dashboard-api';
export type { DashboardApi } from './api/dashboard-api';
