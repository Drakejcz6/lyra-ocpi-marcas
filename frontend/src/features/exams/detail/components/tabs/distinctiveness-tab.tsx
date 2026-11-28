'use client';

/**
 * Tab Distintividad: evaluación de la capacidad distintiva del signo conforme
 * a la Ley No. 17/1999 "De Signos Distintivos", con indicadores de genérico y
 * descriptivo, alerta de carencia y sugerencias del sistema.
 */
import type { ReactNode } from 'react';
import { BrainCircuit, CheckCircle2, CircleAlert, ShieldAlert } from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Skeleton } from '@/components/ui/skeleton';
import { ApiError } from '@/shared/api/api-error';
import { useDistinctiveness } from '@/features/exams/hooks';
import { DISTINCTIVENESS_LABELS, EmptyState, ErrorState, ScoreBadge, SectionCard, ToneBadge } from '@/shared/ui/bits';
import type { DistinctivenessResult } from '@/shared/types';

type LevelTone = 'success' | 'warning' | 'danger';

/** Tono semántico del nivel de distintividad. */
function levelTone(level: DistinctivenessResult['level']): LevelTone {
  if (level === 'HIGH') return 'success';
  if (level === 'MEDIUM') return 'warning';
  return 'danger';
}

/** Mini tarjeta de indicador. */
function CriterionCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</p>
      <div className="mt-2">{children}</div>
    </div>
  );
}

/** Indicador booleano Sí/No con icono semántico (alerta si es afirmativo). */
function BooleanIndicator({ value }: { value: boolean }) {
  return (
    <p className="flex items-center gap-2 text-sm font-medium">
      {value ? (
        <CircleAlert className="size-4 text-red-700 dark:text-red-400" aria-hidden />
      ) : (
        <CheckCircle2 className="size-4 text-green-700 dark:text-green-400" aria-hidden />
      )}
      {value ? 'Sí' : 'No'}
    </p>
  );
}

export function DistinctivenessTab({ examId, hasAnalysis }: { examId: string; hasAnalysis: boolean }) {
  const query = useDistinctiveness(examId, hasAnalysis);
  const notAnalyzed = query.isError && query.error instanceof ApiError && query.error.code === 'NOT_FOUND';

  if (!hasAnalysis || notAnalyzed) {
    return (
      <EmptyState
        title="Sin análisis de IA"
        description="Ejecute el análisis para evaluar la distintividad del signo solicitado."
        icon={<BrainCircuit className="size-6" />}
      />
    );
  }

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy>
        <div className="grid gap-4 lg:grid-cols-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return <ErrorState message={query.error?.message} onRetry={() => void query.refetch()} />;
  }

  const data = query.data;

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-3">
        <CriterionCard title="Nivel de distintividad">
          <div className="flex flex-wrap items-center gap-2">
            <ToneBadge tone={levelTone(data.level)}>{DISTINCTIVENESS_LABELS[data.level]}</ToneBadge>
            <ScoreBadge score={data.confidence} label="Confianza" />
          </div>
        </CriterionCard>
        <CriterionCard title="Es genérica">
          <BooleanIndicator value={data.isGeneric} />
        </CriterionCard>
        <CriterionCard title="Es descriptiva">
          <BooleanIndicator value={data.isDescriptive} />
        </CriterionCard>
      </div>

      {data.isLackingDistinctiveness ? (
        <Alert variant="destructive" role="alert">
          <ShieldAlert aria-hidden />
          <AlertTitle>Posible carencia de distintividad</AlertTitle>
          <AlertDescription>
            Se requiere análisis humano detallado antes de continuar con el examen del signo.
          </AlertDescription>
        </Alert>
      ) : null}

      <SectionCard title="Evaluación del signo" description="Análisis de la IA sobre la capacidad distintiva">
        <p className="text-sm leading-relaxed">{data.explanation}</p>
      </SectionCard>

      <SectionCard title="Normativa aplicable">
        <p className="rounded-md bg-muted p-3 text-sm font-medium text-muted-foreground">{data.normativeReference}</p>
      </SectionCard>

      <SectionCard title="Sugerencias del sistema" description="Recomendaciones para el examen del signo">
        {data.suggestions.length === 0 ? (
          <p className="text-sm text-muted-foreground">Sin sugerencias adicionales para este signo.</p>
        ) : (
          <ul className="space-y-2" aria-label="Sugerencias del sistema">
            {data.suggestions.map((suggestion, index) => (
              <li key={`${suggestion}-${index}`} className="flex items-start gap-2 text-sm">
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-green-700 dark:text-green-400" aria-hidden />
                <span className="leading-relaxed">{suggestion}</span>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  );
}
