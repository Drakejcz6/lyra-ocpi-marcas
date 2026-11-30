'use client';

/**
 * Tab Interferencias: marcas registradas que chocan con el signo solicitado.
 *
 * Pestañas por tipo de similitud. Cada pestaña muestra el SCORE DEL ENFOQUE
 * (`phoneticScore`, `semanticScore`, `visualScore`) y calcula el riesgo con
 * ese score, no con el global. Un ítem con fonética 67 % y global 28 %
 * aparece como 67 % con "Riesgo medio" en "Fonéticas", y como 28 % con
 * "Riesgo bajo" en "Todos".
 *
 * La explicación también cambia por pestaña:
 *  - "Todos": solo los criterios que superaron umbral (los que están en
 *    `similarityTypes`), como "Coincide por Fonética: 67% · Semántica: 78%".
 *  - Pestaña específica: desglose de los tres criterios para comparar, como
 *    "Desglose — Fonética: 67% · Semántica: 12% · Visual: 5%".
 *
 * Si el backend no envía el score individual (interferencia vieja o enfoque
 * no aplicable), se cae al `score` global como fallback.
 */
import { useMemo, useState } from 'react';
import { BrainCircuit, CheckCircle2 } from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ApiError } from '@/shared/api/api-error';
import { useInterferences } from '@/features/exams/hooks';
import {
  EmptyState,
  ErrorState,
  ScoreBadge,
  SectionCard,
  SIMILARITY_LABELS,
  ToneBadge,
} from '@/shared/ui/bits';
import type { Interference, SimilarityType } from '@/shared/types';

type RiskTone = 'success' | 'warning' | 'danger';

interface RiskLevel {
  tone: RiskTone;
  label: string;
}

/** Nivel de riesgo según score del enfoque (0-100): <55 bajo, <75 medio, >=75 alto. */
function riskOf(score: number): RiskLevel {
  if (score >= 75) return { tone: 'danger', label: 'Riesgo alto' };
  if (score >= 55) return { tone: 'warning', label: 'Riesgo medio' };
  return { tone: 'success', label: 'Riesgo bajo' };
}

const TAB_TYPES: { value: SimilarityType; label: string }[] = [
  { value: 'PHONETIC', label: 'Fonéticas' },
  { value: 'SEMANTIC', label: 'Semánticas' },
  { value: 'VISUAL', label: 'Visuales' },
  { value: 'CONCEPTUAL', label: 'Conceptuales' },
];

const ALL_TAB = 'ALL';

/**
 * Score efectivo según el enfoque seleccionado.
 *
 * En "Todos" se usa el `score` global fusionado (el que ordena).
 * En pestañas específicas se usa el score individual del enfoque; si el
 * backend no lo envió (interferencia vieja o enfoque no aplicable), se cae
 * al global como fallback para no mostrar 0.
 */
function scoreForFocus(interference: Interference, focus: SimilarityType | null): number {
  if (!focus) return interference.score;
  const perFocus: Record<SimilarityType, number | null | undefined> = {
    PHONETIC: interference.phoneticScore,
    SEMANTIC: interference.semanticScore,
    VISUAL: interference.visualScore,
    CONCEPTUAL: null, // sin score individual (ver InterferenceItem del backend)
  };
  return perFocus[focus] ?? interference.score;
}

/**
 * Explicación contextual según el enfoque.
 *
 * - En "Todos": lista solo los criterios que superaron el umbral (los que
 *   están en `similarityTypes`). Fallback al `explanation` del backend si no
 *   hay scores individuales (análisis viejos).
 * - En pestaña específica: desglose de los tres criterios (para comparar);
 *   muestra el `explanation` del backend solo si el ítem no tiene ningún
 *   score individual.
 */
function explanationForFocus(
  interference: Interference,
  focus: SimilarityType | null,
): string {
  const parts: string[] = [];

  if (focus === null) {
    // "Todos": solo criterios que superaron el umbral.
    if (
      interference.phoneticScore != null &&
      interference.similarityTypes.includes('PHONETIC')
    ) {
      parts.push(`Fonética: ${interference.phoneticScore.toFixed(0)}%`);
    }
    if (
      interference.semanticScore != null &&
      interference.similarityTypes.includes('SEMANTIC')
    ) {
      parts.push(`Semántica: ${interference.semanticScore.toFixed(0)}%`);
    }
    if (
      interference.visualScore != null &&
      interference.similarityTypes.includes('VISUAL')
    ) {
      parts.push(`Visual: ${interference.visualScore.toFixed(0)}%`);
    }
    if (parts.length > 0) {
      return `Coincide por ${parts.join(' · ')}.`;
    }
    return interference.explanation;
  }

  // Pestaña específica: desglose completo (los tres si están disponibles).
  if (interference.phoneticScore != null) {
    parts.push(`Fonética: ${interference.phoneticScore.toFixed(0)}%`);
  }
  if (interference.semanticScore != null) {
    parts.push(`Semántica: ${interference.semanticScore.toFixed(0)}%`);
  }
  if (interference.visualScore != null) {
    parts.push(`Visual: ${interference.visualScore.toFixed(0)}%`);
  }
  if (parts.length > 0) {
    return `Desglose de similitud — ${parts.join(' · ')}`;
  }
  return interference.explanation;
}

function InterferenceCard({
  interference,
  focus,
}: {
  interference: Interference;
  focus: SimilarityType | null;
}) {
  const effectiveScore = scoreForFocus(interference, focus);
  const risk = riskOf(effectiveScore);
  const scoreLabel = focus
    ? `Similitud ${SIMILARITY_LABELS[focus].toLowerCase()}`
    : undefined;
  const explanation = explanationForFocus(interference, focus);

  return (
    <Card className="py-4">
      <CardContent className="space-y-3 px-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-0.5">
            <p className="break-words font-semibold">{interference.trademarkName}</p>
            <p className="break-words text-sm text-muted-foreground">
              {interference.holder}
            </p>
            {interference.registrationNumber ? (
              <p className="break-all font-mono text-xs text-muted-foreground">
                Registro {interference.registrationNumber}
              </p>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <ToneBadge tone="neutral">Clase {interference.nizaClass}</ToneBadge>
            <ToneBadge tone={interference.source === 'NATIONAL' ? 'info' : 'warning'}>
              {interference.source === 'NATIONAL' ? 'Nacional' : 'Internacional'}
            </ToneBadge>
            <ScoreBadge score={effectiveScore} label={scoreLabel} />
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

        <p className="break-words text-sm leading-relaxed">{explanation}</p>

        {interference.visualSimilarityUrl ? (
          <SectionCard title="Comparación visual de los signos">
            <img
              src={interference.visualSimilarityUrl}
              alt={`Comparación visual con la marca registrada ${interference.trademarkName}`}
              className="block w-full max-w-md rounded-lg border object-contain"
              loading="lazy"
            />
          </SectionCard>
        ) : null}
      </CardContent>
    </Card>
  );
}

function InterferenceList({
  items,
  type,
}: {
  items: Interference[];
  type: SimilarityType | null;
}) {
  if (items.length === 0) {
    return (
      <EmptyState
        title={
          type
            ? `Sin coincidencias ${SIMILARITY_LABELS[type].toLowerCase()}s`
            : 'Sin interferencias detectadas'
        }
        description={
          type
            ? `Ninguna marca del corpus coincide con el signo solicitado por similitud ${SIMILARITY_LABELS[type].toLowerCase()}.`
            : 'No se encontraron marcas registradas con riesgo relevante.'
        }
        icon={<CheckCircle2 className="size-6 text-green-700 dark:text-green-400" />}
      />
    );
  }
  return (
    <ul className="space-y-4" aria-label="Interferencias detectadas">
      {items.map((interference) => (
        <li key={interference.id}>
          <InterferenceCard interference={interference} focus={type} />
        </li>
      ))}
    </ul>
  );
}

export function InterferencesTab({
  examId,
  hasAnalysis,
}: {
  examId: string;
  hasAnalysis: boolean;
}) {
  const query = useInterferences(examId, hasAnalysis);
  const [tab, setTab] = useState<string>(ALL_TAB);
  const notAnalyzed =
    query.isError && query.error instanceof ApiError && query.error.code === 'NOT_FOUND';

  const groups = useMemo(() => {
    const items = query.data ?? [];
    const byType: Record<SimilarityType, Interference[]> = {
      PHONETIC: [],
      SEMANTIC: [],
      VISUAL: [],
      CONCEPTUAL: [],
    };
    for (const item of items) {
      for (const t of item.similarityTypes) {
        if (t in byType) byType[t as SimilarityType].push(item);
      }
    }
    return { all: items, byType };
  }, [query.data]);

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
    return (
      <ErrorState
        message={query.error?.message}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const total = groups.all.length;
  const counts = {
    PHONETIC: groups.byType.PHONETIC.length,
    SEMANTIC: groups.byType.SEMANTIC.length,
    VISUAL: groups.byType.VISUAL.length,
    CONCEPTUAL: groups.byType.CONCEPTUAL.length,
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <ToneBadge tone="info">{total} resultados totales</ToneBadge>
        <p className="text-xs text-muted-foreground">
          Cada pestaña muestra el porcentaje de similitud de SU criterio, no el global. Una misma
          marca puede aparecer en varias pestañas si coincide por más de un criterio.
        </p>
      </div>

      <Tabs value={tab} onValueChange={setTab} className="space-y-4">
        <TabsList className="flex h-auto w-full flex-wrap justify-start gap-1">
          <TabsTrigger value={ALL_TAB}>
            Todos{' '}
            <span className="ml-1.5 tabular-nums text-xs text-muted-foreground">
              ({total})
            </span>
          </TabsTrigger>
          {TAB_TYPES.map(({ value, label }) => (
            <TabsTrigger key={value} value={value}>
              {label}{' '}
              <span className="ml-1.5 tabular-nums text-xs text-muted-foreground">
                ({counts[value]})
              </span>
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value={ALL_TAB} className="mt-0">
          <InterferenceList items={groups.all} type={null} />
        </TabsContent>
        {TAB_TYPES.map(({ value }) => (
          <TabsContent key={value} value={value} className="mt-0">
            <InterferenceList items={groups.byType[value]} type={value} />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}