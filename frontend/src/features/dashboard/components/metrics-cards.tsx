'use client';

/**
 * Tarjetas de indicadores del panel (presentacional puro, sin hooks).
 * Recibe el `DashboardSummary` ya agregado por el servidor (GET
 * /dashboard/summary) junto a los estados de la consulta:
 *  - Skeleton en carga (4 placeholders).
 *  - EmptyState cuando los cuatro indicadores valen 0 (sistema sin datos).
 *  - ErrorState con reintento cuando la consulta falla.
 */
import { BrainCircuit, Clock, FileStack, ShieldAlert } from 'lucide-react';
import { Skeleton } from '@/components/ui/skeleton';
import { formatDuration } from '@/shared/lib/format';
import { EmptyState, ErrorState, StatCard } from '@/shared/ui/bits';
import type { DashboardSummary } from '@/shared/types';

export interface MetricsCardsProps {
  /** Resumen agregado del panel (undefined durante la primera carga). */
  summary?: DashboardSummary;
  /** true mientras TanStack Query resuelve la primera carga. */
  isLoading: boolean;
  /** true si la consulta falló (tras agotar los reintentos). */
  isError: boolean;
  /** Reintento de la consulta (botón Reintentar del ErrorState). */
  onRetry: () => void;
}

/** true cuando el sistema no tiene ningún dato que mostrar (todo a 0). */
function isBlankSummary(summary: DashboardSummary): boolean {
  return (
    summary.totalPending === 0 &&
    summary.totalInAnalysis === 0 &&
    summary.totalLowConfidence === 0 &&
    summary.avgResolutionTimeSeconds === 0
  );
}

export function MetricsCards({ summary, isLoading, isError, onRetry }: MetricsCardsProps) {
  if (isError) {
    return <ErrorState message="No se pudieron cargar las métricas del panel." onRetry={onRetry} />;
  }

  if (isLoading || !summary) {
    return (
      <section
        aria-label="Indicadores del panel"
        aria-busy="true"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        {Array.from({ length: 4 }, (_, index) => (
          <div key={index} className="rounded-lg border bg-card py-4" aria-hidden>
            <div className="space-y-3 px-4">
              <Skeleton className="h-3 w-32" />
              <Skeleton className="h-8 w-16" />
              <Skeleton className="h-3 w-44" />
            </div>
          </div>
        ))}
      </section>
    );
  }

  if (isBlankSummary(summary)) {
    return (
      <EmptyState
        title="Aún no hay datos en el panel"
        description="Cuando se registren solicitudes y se ejecuten análisis, los indicadores del examen sustantivo aparecerán aquí."
      />
    );
  }

  return (
    <section aria-label="Indicadores del panel" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        title="Solicitudes pendientes"
        value={summary.totalPending}
        hint="En cola o sin iniciar"
        icon={<FileStack className="size-4" aria-hidden />}
        tone="info"
      />
      <StatCard
        title="Análisis en proceso"
        value={summary.totalInAnalysis}
        hint="Jobs de IA ejecutándose"
        icon={<BrainCircuit className="size-4" aria-hidden />}
        tone="warning"
      />
      <StatCard
        title="Casos de baja confianza"
        value={summary.totalLowConfidence}
        hint="Confianza IA < 70%: revisión humana obligatoria"
        icon={<ShieldAlert className="size-4" aria-hidden />}
        tone="danger"
      />
      <StatCard
        title="Tiempo promedio de resolución"
        value={formatDuration(summary.avgResolutionTimeSeconds)}
        hint="Última decisión humana − presentación (exámenes resueltos)"
        icon={<Clock className="size-4" aria-hidden />}
        tone="success"
      />
    </section>
  );
}
