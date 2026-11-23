'use client';

/**
 * Página del Panel del examinador (dashboard).
 * Métricas globales del examen sustantivo, actividad semanal (Recharts) y
 * tablas compactas de casos por atender y de baja confianza. No llama a
 * endpoints: solo orquesta los hooks de dominio y componentes compartidos.
 */
import {
  ArrowRight,
  BrainCircuit,
  Clock,
  FileStack,
  LayoutDashboard,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { ColumnDef } from '@tanstack/react-table';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { navigate } from '@/app/router/router';
import { useDashboardMetrics } from '@/features/dashboard/hooks';
import { useExams } from '@/features/exams/hooks';
import { formatDate } from '@/shared/lib/format';
import {
  EmptyState,
  ErrorState,
  PageHeader,
  ScoreBadge,
  SectionCard,
  StatCard,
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
  const metrics = useDashboardMetrics();
  const attention = useExams({ ordering: '-filedAt', page: 1, pageSize: 8 });
  const lowConfidence = useExams({ confidence: 'low', ordering: '-filedAt', page: 1, pageSize: 5 });

  const weekly = metrics.data?.weekly ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Panel del examinador"
        description="Resumen del estado del examen sustantivo asistido por IA"
        icon={<LayoutDashboard className="size-5" aria-hidden />}
      />

      {metrics.isError ? (
        <ErrorState
          message="No se pudieron cargar las métricas del panel."
          onRetry={() => metrics.refetch()}
        />
      ) : (
        <>
          <section
            aria-label="Indicadores del panel"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            <StatCard
              title="Solicitudes pendientes"
              value={metrics.data?.pending ?? 0}
              hint="En cola o sin iniciar"
              icon={<FileStack className="size-4" aria-hidden />}
              tone="info"
              isLoading={metrics.isLoading}
            />
            <StatCard
              title="Análisis en proceso"
              value={metrics.data?.inAnalysis ?? 0}
              hint="Jobs de IA ejecutándose"
              icon={<BrainCircuit className="size-4" aria-hidden />}
              tone="warning"
              isLoading={metrics.isLoading}
            />
            <StatCard
              title="Casos de baja confianza"
              value={metrics.data?.lowConfidence ?? 0}
              hint="Confianza IA < 70%: revisión humana obligatoria"
              icon={<ShieldAlert className="size-4" aria-hidden />}
              tone="danger"
              isLoading={metrics.isLoading}
            />
            <StatCard
              title="Tiempo promedio de resolución"
              value={metrics.data ? `${metrics.data.avgProcessingTimeDays} días` : '0 días'}
              icon={<Clock className="size-4" aria-hidden />}
              tone="success"
              isLoading={metrics.isLoading}
            />
          </section>

          <SectionCard
            title="Actividad de la semana"
            description="Exámenes completados y solicitudes nuevas por día"
          >
            {metrics.isLoading ? (
              <Skeleton className="h-[240px] w-full" aria-hidden />
            ) : weekly.length === 0 ? (
              <EmptyState
                title="Sin actividad registrada esta semana"
                description="Cuando se completen análisis o lleguen nuevas solicitudes verá el detalle aquí."
              />
            ) : (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={weekly} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12 }} />
                  <YAxis
                    allowDecimals={false}
                    width={28}
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 12 }}
                  />
                  <Tooltip
                    cursor={{ fill: 'rgba(13, 148, 136, 0.08)' }}
                    contentStyle={{
                      backgroundColor: 'var(--card)',
                      color: 'var(--foreground)',
                      border: '1px solid var(--border)',
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                    labelStyle={{ color: 'var(--muted-foreground)' }}
                    formatter={(value, name) => [
                      `${value} ${Number(value) === 1 ? 'examen' : 'exámenes'}`,
                      String(name),
                    ]}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="completados" name="Completados" fill="#0d9488" radius={[3, 3, 0, 0]} maxBarSize={28} />
                  <Bar dataKey="nuevos" name="Nuevos" fill="#d97706" radius={[3, 3, 0, 0]} maxBarSize={28} />
                </BarChart>
              </ResponsiveContainer>
            )}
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
