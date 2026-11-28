'use client';

/**
 * Serie semanal de solicitudes presentadas (presentacional puro, sin hooks).
 * Recibe `DashboardSummary.weeklySeries` (12 semanas ISO, actual incluida)
 * ya calculado en el backend; eje X "sem 1"…"sem 12" y tooltip en español.
 */
import { useMemo } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Skeleton } from '@/components/ui/skeleton';
import { EmptyState } from '@/shared/ui/bits';
import type { DashboardWeeklyPoint } from '@/shared/types';

export interface WeeklyChartProps {
  /** Serie semanal del contrato (12 puntos; vacía si no hubo actividad). */
  series: DashboardWeeklyPoint[];
  isLoading: boolean;
}

/** Punto de la serie con la etiqueta posicional del eje X ("sem N"). */
interface WeekDatum extends DashboardWeeklyPoint {
  label: string;
}

export function WeeklyChart({ series, isLoading }: WeeklyChartProps) {
  const data = useMemo<WeekDatum[]>(
    () => series.map((point, index) => ({ ...point, label: `sem ${index + 1}` })),
    [series],
  );

  if (isLoading) {
    return <Skeleton className="h-[240px] w-full" aria-hidden />;
  }

  if (data.length === 0) {
    return (
      <EmptyState
        title="Sin actividad en las últimas 12 semanas"
        description="Las solicitudes registradas aparecerán en esta serie semanal en cuanto lleguen nuevos expedientes."
      />
    );
  }

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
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
          labelFormatter={(label, payload) => {
            const datum = payload?.[0]?.payload as WeekDatum | undefined;
            return datum ? `Semana ${datum.week} (${datum.label})` : String(label);
          }}
          formatter={(value) => [
            `${value} ${Number(value) === 1 ? 'solicitud' : 'solicitudes'}`,
            'Presentadas',
          ]}
        />
        <Bar dataKey="count" name="Presentadas" fill="#0d9488" radius={[3, 3, 0, 0]} maxBarSize={28} />
      </BarChart>
    </ResponsiveContainer>
  );
}
