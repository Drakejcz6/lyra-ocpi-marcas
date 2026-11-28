'use client';

/**
 * Top de clases de Niza del panel (presentacional puro, sin hooks).
 * Lista ordenada (count desc) con barra de progreso proporcional al máximo
 * de la lista; vacío amable cuando no hay datos de clasificación.
 */
import { Skeleton } from '@/components/ui/skeleton';
import { Progress } from '@/components/ui/progress';
import { EmptyState, ToneBadge } from '@/shared/ui/bits';
import type { DashboardNizaClassPoint } from '@/shared/types';

export interface NizaBreakdownProps {
  /** Top 10 clases del contrato (count desc, clase asc). */
  byNizaClass: DashboardNizaClassPoint[];
  isLoading: boolean;
}

export function NizaBreakdown({ byNizaClass, isLoading }: NizaBreakdownProps) {
  if (isLoading) {
    return (
      <div className="space-y-4" aria-busy="true">
        {Array.from({ length: 5 }, (_, index) => (
          <div key={index} className="space-y-2" aria-hidden>
            <Skeleton className="h-5 w-28" />
            <Skeleton className="h-2 w-full" />
          </div>
        ))}
      </div>
    );
  }

  if (byNizaClass.length === 0) {
    return (
      <EmptyState
        title="Sin datos de clasificación"
        description="El top de clases de Niza se calculará cuando existan solicitudes registradas."
      />
    );
  }

  const maxCount = Math.max(...byNizaClass.map((entry) => entry.count));

  return (
    <ul className="space-y-4" aria-label="Clases de Niza más frecuentes">
      {byNizaClass.map((entry) => (
        <li key={entry.class} className="space-y-1.5">
          <div className="flex items-center justify-between gap-3">
            <ToneBadge tone="info">Clase {entry.class}</ToneBadge>
            <span className="tabular-nums text-sm text-muted-foreground">
              {entry.count} {entry.count === 1 ? 'examen' : 'exámenes'}
            </span>
          </div>
          <Progress
            value={(entry.count / maxCount) * 100}
            aria-label={`Clase ${entry.class}: ${entry.count} ${entry.count === 1 ? 'examen' : 'exámenes'}`}
          />
        </li>
      ))}
    </ul>
  );
}
