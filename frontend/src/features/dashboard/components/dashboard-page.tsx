'use client';

/**
 * Página del Panel del examinador (dashboard).
 *
 * RNF03: consume UNA llamada agregada (GET /dashboard/summary vía
 * `useDashboardSummary`) — ya NO itera GET /exams para calcular métricas en
 * cliente. Las dos tablas compactas ("Casos que requieren atención" y "Baja
 * confianza") mantienen queries cortas y paginadas a /exams (pageSize 8 y 5)
 * SOLO para listar casos, nunca para agregados.
 *
 * El header expone el botón "Actualizar" (refetch manual) y el instante
 * `lastUpdated` del servidor formateado en America/Havana.
 */
import { ArrowRight, LayoutDashboard, RefreshCw, ShieldCheck } from 'lucide-react';
import type { ColumnDef } from '@tanstack/react-table';
import { Button } from '@/components/ui/button';
import { navigate } from '@/app/router/router';
import { MetricsCards } from '@/features/dashboard/components/metrics-cards';
import { NizaBreakdown } from '@/features/dashboard/components/niza-breakdown';
import { WeeklyChart } from '@/features/dashboard/components/weekly-chart';
import { useDashboardSummary } from '@/features/dashboard/hooks/use-dashboard-summary';
import { useExams } from '@/features/exams/hooks';
import { formatDate, formatDateTime } from '@/shared/lib/format';
import {
  EmptyState,
  PageHeader,
  ScoreBadge,
  SectionCard,
  StatusBadge,
  ToneBadge,
} from '@/shared/ui/bits';
import { DataTable } from '@/shared/ui/data-table';
import type { ExamSummary } from '@/shared/types';

/* ------------------------- columnas compactas compartidas ------------------------- */

const filedAtColumn: ColumnDef<ExamSummary, unknown> = {
  id: 'filedAt',
  header: 'Presentada',
  cell: ({ row }) => <span className="tabular-nums">{formatDate(row.original.filedAt)}</span>,
};

const assignedToColumn: ColumnDef<ExamSummary, unknown> = {
  id: 'assignedTo',
  header: 'Asignado a',
  cell: ({ row }) => (
    <span className="block max-w-[160px] truncate" title={row.original.assignedTo ?? undefined}>
      {row.original.assignedTo ?? '—'}
    </span>
  ),
};

/** Columnas base compartidas entre las tablas compactas del panel. */
function buildCompactColumns(lastColumn: ColumnDef<ExamSummary, unknown>): ColumnDef<ExamSummary, unknown>[] {
  return [
    {
      id: 'fileNumber',
      header: 'Expediente',
      cell: ({ row }) => <span className="font-medium tabular-nums">{row.original.fileNumber}</span>,
    },
    {
      id: 'trademarkName',
      header: 'Marca solicitada',
      cell: ({ row }) => (
        <span className="block max-w-[220px] truncate font-medium" title={row.original.trademarkName}>
          {row.original.trademarkName}
        </span>
      ),
    },
    {
      id: 'nizaClass',
      header: 'Clase',
      cell: ({ row }) => <ToneBadge tone="info">Clase {row.original.nizaClass}</ToneBadge>,
    },
    {
      id: 'status',
      header: 'Estado',
      cell: ({ row }) => <StatusBadge status={row.original.status} />,
    },
    {
      id: 'aiConfidence',
      header: 'Confianza IA',
      cell: ({ row }) => <ScoreBadge score={row.original.aiConfidence} />,
    },
    lastColumn,
  ];
}

const ATTENTION_COLUMNS = buildCompactColumns(filedAtColumn);
const LOW_CONFIDENCE_COLUMNS = buildCompactColumns(assignedToColumn);

/* --------------------------------- página --------------------------------- */

/** Panel del examinador: resumen del examen sustantivo asistido por IA. */
export function DashboardPage() {
  const summary = useDashboardSummary();
  const attention = useExams({ ordering: '-filedAt', page: 1, pageSize: 8 });
  const lowConfidence = useExams({ confidence: 'low', ordering: '-filedAt', page: 1, pageSize: 5 });

  const refresh = () => void summary.refetch();

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Panel del examinador"
        description="Resumen del estado del examen sustantivo asistido por IA"
        icon={<LayoutDashboard className="size-5" aria-hidden />}
        actions={
          <>
            {summary.data ? (
              <span className="text-xs text-muted-foreground" aria-live="polite">
                Actualizado: {formatDateTime(summary.data.lastUpdated)}
              </span>
            ) : null}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={refresh}
              disabled={summary.isFetching}
            >
              <RefreshCw className={summary.isFetching ? 'animate-spin' : undefined} aria-hidden />
              Actualizar
            </Button>
          </>
        }
      />

      <MetricsCards
        summary={summary.data}
        isLoading={summary.isLoading}
        isError={summary.isError}
        onRetry={refresh}
      />

      {summary.isError ? null : (
        <>
          <SectionCard
            title="Actividad de presentación"
            description="Solicitudes nuevas por semana ISO (últimas 12 semanas)"
          >
            <WeeklyChart series={summary.data?.weeklySeries ?? []} isLoading={summary.isLoading} />
          </SectionCard>

          <SectionCard
            title="Clases de Niza más frecuentes"
            description="Top 10 clases por número de expedientes en examen"
          >
            <NizaBreakdown byNizaClass={summary.data?.byNizaClass ?? []} isLoading={summary.isLoading} />
          </SectionCard>
        </>
      )}

      <SectionCard
        title="Casos que requieren atención"
        description="Últimas solicitudes y revisiones pendientes, ordenadas por fecha de presentación"
        actions={
          <Button type="button" variant="outline" size="sm" onClick={() => navigate('/exams')}>
            Ver toda la cola
            <ArrowRight aria-hidden />
          </Button>
        }
      >
        <DataTable
          columns={ATTENTION_COLUMNS}
          data={attention.data?.results}
          isLoading={attention.isLoading}
          error={attention.isError ? 'No se pudo cargar la lista de solicitudes.' : null}
          onRetry={() => attention.refetch()}
          emptyTitle="No hay solicitudes en la cola"
          emptyDescription="Cuando se registren nuevas solicitudes aparecerán aquí."
          hidePagination
          onRowClick={(row) => navigate('/exams/' + row.id)}
        />
      </SectionCard>

      <SectionCard
        title="Baja confianza — revisión humana obligatoria"
        description="Casos con confianza de la IA inferior al 70% que exigen decisión del examinador."
      >
        <DataTable
          columns={LOW_CONFIDENCE_COLUMNS}
          data={lowConfidence.data?.results}
          isLoading={lowConfidence.isLoading}
          error={lowConfidence.isError ? 'No se pudo cargar los casos de baja confianza.' : null}
          onRetry={() => lowConfidence.refetch()}
          emptyState={
            <EmptyState
              title="Sin casos de baja confianza actualmente"
              description="Todos los análisis recientes superan el umbral del 70% de confianza."
              icon={<ShieldCheck className="size-6" aria-hidden />}
            />
          }
          hidePagination
          onRowClick={(row) => navigate('/exams/' + row.id)}
        />
      </SectionCard>
    </div>
  );
}
