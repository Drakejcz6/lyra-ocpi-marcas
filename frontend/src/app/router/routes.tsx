'use client';

/**
 * Registro central de rutas de la SPA con control de acceso por rol.
 */
import type { ComponentType } from 'react';
import type { Role } from '@/shared/types';
import { LoginPage } from '@/features/auth/components/login-page';
import { DashboardPage } from '@/features/dashboard/components/dashboard-page';
import { ExamsListPage } from '@/features/exams/list/components/exams-list-page';
import { ExamDetailPage } from '@/features/exams/detail/components/exam-detail-page';
import { BatchPage } from '@/features/batch/components/batch-page';
import { GlossaryPage } from '@/features/glossary/components/glossary-page';
import { MonitoringPage } from '@/features/admin/monitoring/components/monitoring-page';
import { ModelVersionsPage } from '@/features/admin/model-versions/components/model-versions-page';
import { RetrainingPage } from '@/features/admin/retraining/components/retraining-page';
import { AuditLogsPage } from '@/features/admin/audit/components/audit-logs-page';
import { UsersPage } from '@/features/users/components/users-page';

export interface AppRoute {
  /** Patrón con parámetros, ej: "/exams/:id". */
  path: string;
  component: ComponentType<RouteComponentProps>;
  roles?: Role[];
  isPublic?: boolean;
  title: string;
}

export interface RouteComponentProps {
  params: Record<string, string>;
}

export const ROUTES: AppRoute[] = [
  { path: '/login', component: () => <LoginPage />, isPublic: true, title: 'Iniciar sesión' },
  { path: '/', component: () => <DashboardPage />, title: 'Panel' },
  { path: '/exams', component: () => <ExamsListPage />, title: 'Cola de exámenes' },
  { path: '/exams/:id', component: (props) => <ExamDetailPage examId={props.params.id} />, title: 'Detalle de examen' },
  { path: '/batch', component: () => <BatchPage />, title: 'Lotes de documentos' },
  { path: '/glossary', component: () => <GlossaryPage />, title: 'Glosario Niza' },
  { path: '/admin/monitoring', component: () => <MonitoringPage />, roles: ['ADMIN'], title: 'Monitoreo del modelo' },
  { path: '/admin/model-versions', component: () => <ModelVersionsPage />, roles: ['ADMIN'], title: 'Versiones del modelo' },
  { path: '/admin/retraining', component: () => <RetrainingPage />, roles: ['ADMIN'], title: 'Re-entrenamiento' },
  { path: '/admin/audit', component: () => <AuditLogsPage />, roles: ['ADMIN'], title: 'Auditoría' },
  { path: '/users', component: () => <UsersPage />, roles: ['ADMIN'], title: 'Usuarios y roles' },
];
