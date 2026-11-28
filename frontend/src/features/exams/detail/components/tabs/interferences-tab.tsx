'use client';

/**
 * Tab Interferencias: marcas registradas que chocan con el signo solicitado,
 * ordenadas por score de similitud descendente, con nivel de riesgo,
 * tipos de similitud y comparación visual cuando está disponible.
 */
import { BrainCircuit, CheckCircle2 } from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { ApiError } from '@/shared/api/api-error';
import { useInterferences } from '@/features/exams/hooks';
import { EmptyState, ErrorState, ScoreBadge, SectionCard, SIMILARITY_LABELS, ToneBadge } from '@/shared/ui/bits';

type RiskTone = 'success' | 'warning' | 'danger';

interface RiskLevel {
  tone: RiskTone;
  label: string;
}

/** Nivel de riesgo según score de similitud (0-100): <55 bajo, <75 medio, >=75 alto. */
function riskOf(score: number): RiskLevel {
  if (score >= 75) return { tone: 'danger', label: 'Riesgo alto' };
  if (score >= 55) return { tone: 'warning', label: 'Riesgo medio' };
  return { tone: 'success', label: 'Riesgo bajo' };
}

export function InterferencesTab({ examId, hasAnalysis }: { examId: string; hasAnalysis: boolean }) {
  const query = useInterferences(examId, hasAnalysis);
  const notAnalyzed = query.isError && query.error instanceof ApiError && query.error.code === 'NOT_FOUND';

  if (!hasAnalysis || notAnalyzed) {
    return (
      <EmptyState
        title="Sin análisis de IA"
        description="Ejecute el análisis para detectar interferencias con marcas registradas."
        icon={<BrainCircuit className="size-6" />}
      />
    );
  }

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy>
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return <ErrorState message={query.error?.message} onRetry={() => void query.refetch()} />;
  }

  const items = query.data;

  if (items.length === 0) {
    return (
      <EmptyState
        title="Sin interferencias detectadas"
        description="No se encontraron marcas registradas con riesgo relevante."
        icon={<CheckCircle2 className="size-6 text-green-700 dark:text-green-400" />}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <ToneBadge tone="info">{items.length} resultados</ToneBadge>
        <p className="text-xs text-muted-foreground">
          Ordenadas por score de similitud descendente. Similitud ≥75% implica riesgo alto de denegación.
        </p>
      </div>

      <ul className="space-y-4" aria-label="Interferencias detectadas">
        {items.map((interference) => {
          const risk = riskOf(interference.score);
          return (
            <li key={interference.id}>
              <Card className="py-4">
                <CardContent className="space-y-3 px-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 space-y-0.5">
                      <p className="font-semibold">{interference.trademarkName}</p>
                      <p className="text-sm text-muted-foreground">{interference.holder}</p>
                      {interference.registrationNumber ? (
                        <p className="font-mono text-xs text-muted-foreground">
                          Registro {interference.registrationNumber}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <ToneBadge tone="neutral">Clase {interference.nizaClass}</ToneBadge>
                      <ToneBadge tone={interference.source === 'NATIONAL' ? 'info' : 'warning'}>
                        {interference.source === 'NATIONAL' ? 'Nacional' : 'Internacional'}
                      </ToneBadge>
                      <ScoreBadge score={interference.score} />
                    </div>
                  </div>

                  <div
                    className="flex flex-wrap items-center gap-1.5"
                    role="status"
                    aria-label={`Nivel de riesgo: ${risk.label}`}
                  >
                    <ToneBadge tone={risk.tone}>{risk.label}</ToneBadge>
                    {interference.similarityTypes.map((type) => (
                      <ToneBadge key={type} tone="info">
                        {SIMILARITY_LABELS[type]}
                      </ToneBadge>
                    ))}
                  </div>

                  <p className="text-sm leading-relaxed">{interference.explanation}</p>

                  {interference.visualSimilarityUrl ? (
                    <SectionCard title="Comparación visual de los signos">
                      <img
                        src={interference.visualSimilarityUrl}
                        alt={`Comparación visual con la marca registrada ${interference.trademarkName}`}
                        className="w-full max-w-md rounded-lg border"
                        loading="lazy"
                      />
                    </SectionCard>
                  ) : null}
                </CardContent>
              </Card>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
