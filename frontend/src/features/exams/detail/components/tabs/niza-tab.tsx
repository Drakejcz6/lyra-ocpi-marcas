'use client';

/**
 * Tab Clasificación Niza: validación de los términos declarados contra la
 * 10.ª edición de la Clasificación de Niza, agrupados POR CLASE.
 *
 * Estados de validación (tres, no dos):
 *  - `valid`            → `isValid=true` y `confidence >= 75`.
 *  - `low-confidence`   → `isValid=true` pero `confidence < 75`.
 *  - `reclassify`       → `isValid=false`.
 *
 * Nota de validez por clase (Cuba, Decreto-Ley 203/2000):
 *   - Cuba mantiene clases adicionales (46+) para expedientes históricos.
 *     Cuando el término es válido en clase >45, el backend envía una
 *     `observation` explicativa (ver `niza_class_validity_note` en
 *     `apps/niza/services.py`). El frontend la muestra y ofrece un botón
 *     "Copiar término" para pegar la descripción correcta en otro sistema.
 */
import { useMemo, useState } from 'react';
import {
  BrainCircuit,
  Check,
  CheckCircle2,
  CircleAlert,
  Copy,
  Filter,
  ShieldAlert,
} from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { ApiError } from '@/shared/api/api-error';
import { useNizaValidation } from '@/features/exams/hooks';
import {
  EmptyState,
  ErrorState,
  ScoreBadge,
  SectionCard,
  ToneBadge,
} from '@/shared/ui/bits';
import type { NizaItem, NizaValidation } from '@/shared/types';

const LOW_CONFIDENCE_THRESHOLD = 75;

/* ------------------------------ copy button ----------------------------- */

function CopyButton({ text, label = 'Copiar término' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // clipboard puede fallar en http:// (no https) o por permisos.
    }
  };
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      onClick={handleCopy}
      aria-label={label}
      title={copied ? 'Copiado' : label}
      className="size-6 shrink-0"
    >
      {copied ? (
        <Check className="size-3.5 text-green-700" aria-hidden />
      ) : (
        <Copy className="size-3.5" aria-hidden />
      )}
    </Button>
  );
}

/* ------------------------- separación de términos ------------------------ */

function splitTerms(term: string): string[] {
  const parts = term
    .split(/[;\n,]+/)
    .map((t) => t.trim())
    .filter((t) => t.length > 0);
  return parts.length > 0 ? parts : [term];
}

/* ---------------------------- estado de revisión ------------------------- */

type ReviewState = 'valid' | 'low-confidence' | 'reclassify';

function reviewStateOf(item: NizaItem): ReviewState {
  if (!item.isValid) return 'reclassify';
  if (item.confidence < LOW_CONFIDENCE_THRESHOLD) return 'low-confidence';
  return 'valid';
}

function needsReview(item: NizaItem): boolean {
  return reviewStateOf(item) !== 'valid';
}

/* ------------------------------ validez por clase ----------------------- */

/** Nota de validez en clases >45 (Decreto-Ley 203/2000 Cuba). */
function hasClassValidityNote(item: NizaItem): boolean {
  return (
    item.isValid &&
    typeof item.observation === 'string' &&
    item.observation.includes('Decreto-Ley 203/2000')
  );
}

/* ----------------------------- agrupamiento ------------------------------ */

interface ClassGroup {
  nizaClass: number;
  items: NizaItem[];
  total: number;
  valid: number;
  lowConfidence: number;
  reclassify: number;
  review: number;
}

type ClassHealth = 'ok' | 'mixed' | 'bad';

function healthOf(group: ClassGroup): ClassHealth {
  if (group.review === 0) return 'ok';
  if (group.valid === 0) return 'bad';
  return 'mixed';
}

const HEALTH_LABEL: Record<ClassHealth, string> = {
  ok: 'Todos válidos',
  mixed: 'Mezcla',
  bad: 'Requiere revisión',
};

const HEALTH_TONE: Record<ClassHealth, 'success' | 'warning' | 'danger'> = {
  ok: 'success',
  mixed: 'warning',
  bad: 'danger',
};

function groupByClass(items: NizaItem[]): ClassGroup[] {
  const expanded: NizaItem[] = [];
  for (const item of items) {
    const terms = splitTerms(item.term);
    terms.forEach((subTerm, idx) => {
      expanded.push({
        ...item,
        id: terms.length > 1 ? `${item.id}#${idx}` : item.id,
        term: subTerm,
      });
    });
  }

  const byClass = new Map<number, NizaItem[]>();
  for (const item of expanded) {
    const arr = byClass.get(item.currentClass) ?? [];
    arr.push(item);
    byClass.set(item.currentClass, arr);
  }

  const groups: ClassGroup[] = [];
  for (const [nizaClass, list] of byClass) {
    const sorted = [...list].sort((a, b) => {
      const aReview = needsReview(a) ? 0 : 1;
      const bReview = needsReview(b) ? 0 : 1;
      if (aReview !== bReview) return aReview - bReview;
      return a.term.localeCompare(b.term, 'es');
    });
    let valid = 0;
    let lowConfidence = 0;
    let reclassify = 0;
    for (const item of sorted) {
      const s = reviewStateOf(item);
      if (s === 'valid') valid += 1;
      else if (s === 'low-confidence') lowConfidence += 1;
      else reclassify += 1;
    }
    groups.push({
      nizaClass,
      items: sorted,
      total: sorted.length,
      valid,
      lowConfidence,
      reclassify,
      review: lowConfidence + reclassify,
    });
  }
  groups.sort((a, b) => a.nizaClass - b.nizaClass);
  return groups;
}

/* ------------------------------ subcomponentes --------------------------- */

function GlobalSummary({ data, groups }: { data: NizaValidation; groups: ClassGroup[] }) {
  const totalClasses = groups.length;
  const totalTerms = groups.reduce((acc, g) => acc + g.total, 0);
  const totalValid = groups.reduce((acc, g) => acc + g.valid, 0);
  const totalLow = groups.reduce((acc, g) => acc + g.lowConfidence, 0);
  const totalReclassify = groups.reduce((acc, g) => acc + g.reclassify, 0);
  const totalReview = totalLow + totalReclassify;

  return (
    <SectionCard
      title="Resumen de validación Niza"
      description="Contraste de la lista declarada con la Clasificación de Niza, agrupado por clase"
      actions={<ScoreBadge score={data.overallConfidence} label="Confianza global" />}
    >
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-lg border p-3">
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Clases</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{totalClasses}</p>
          </div>
          <div className="rounded-lg border p-3">
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Términos</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{totalTerms}</p>
          </div>
          <div className="rounded-lg border border-green-200 bg-green-50 p-3 dark:border-green-900 dark:bg-green-950/30">
            <p className="text-xs font-medium uppercase tracking-wide text-green-800 dark:text-green-300">Válidos</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-green-900 dark:text-green-200">{totalValid}</p>
          </div>
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/30">
            <p className="text-xs font-medium uppercase tracking-wide text-amber-800 dark:text-amber-300">Baja confianza</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-amber-900 dark:text-amber-200">{totalLow}</p>
          </div>
          <div className="rounded-lg border border-red-200 bg-red-50 p-3 dark:border-red-900 dark:bg-red-950/30">
            <p className="text-xs font-medium uppercase tracking-wide text-red-800 dark:text-red-300">Reclasificar</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-red-900 dark:text-red-200">{totalReclassify}</p>
          </div>
        </div>

        <Alert variant={totalReview === 0 ? 'default' : 'destructive'} role={totalReview === 0 ? 'status' : 'alert'}>
          {totalReview === 0 ? <CheckCircle2 aria-hidden /> : <CircleAlert aria-hidden />}
          <AlertTitle>
            {totalReview === 0
              ? 'Clasificación consistente con Niza'
              : `${totalReview} término(s) requieren revisión`}
          </AlertTitle>
          <AlertDescription>
            {totalReview === 0
              ? 'Todos los términos declarados corresponden a la clase indicada con confianza suficiente.'
              : 'Ámbar: la clase declarada coincide, pero el motor no está seguro (baja confianza). Rojo: el motor sugiere una clase distinta con confianza suficiente.'}
          </AlertDescription>
        </Alert>

        {data.summary ? <p className="text-sm leading-relaxed">{data.summary}</p> : null}
      </div>
    </SectionCard>
  );
}

function ClassSummaryCards({ groups }: { groups: ClassGroup[] }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {groups.map((g) => {
        const health = healthOf(g);
        return (
          <div
            key={g.nizaClass}
            className="rounded-lg border p-3"
            aria-label={`Clase ${g.nizaClass}: ${g.valid} válidos, ${g.review} a revisar`}
          >
            <div className="flex items-center justify-between gap-2">
              <p className="font-medium">Clase {g.nizaClass}</p>
              <ToneBadge tone={HEALTH_TONE[health]}>{HEALTH_LABEL[health]}</ToneBadge>
            </div>
            <p className="mt-1 text-sm text-muted-foreground tabular-nums">
              {g.valid} / {g.total} válidos
              {g.review > 0 ? (
                <span className="ml-1 text-amber-700 dark:text-amber-400">· {g.review} a revisar</span>
              ) : null}
            </p>
          </div>
        );
      })}
    </div>
  );
}

function StatusCell({ item }: { item: NizaItem }) {
  const state = reviewStateOf(item);
  if (state === 'valid') {
    return (
      <span className="inline-flex items-center gap-1 text-green-800 dark:text-green-300">
        <CheckCircle2 className="size-4 shrink-0" aria-hidden />
        <span className="text-sm">Válido</span>
      </span>
    );
  }
  if (state === 'low-confidence') {
    return (
      <span className="inline-flex items-center gap-1 text-amber-800 dark:text-amber-300">
        <ShieldAlert className="size-4 shrink-0" aria-hidden />
        <span className="text-sm">Revisar — confianza baja</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-red-800 dark:text-red-300">
      <CircleAlert className="size-4 shrink-0" aria-hidden />
      <span className="text-sm">Revisar — reclasificar</span>
    </span>
  );
}

function ClassSection({ group }: { group: ClassGroup }) {
  const health = healthOf(group);
  return (
    <SectionCard
      title={`Clase ${group.nizaClass}`}
      description={`${group.valid} válidos · ${group.lowConfidence} baja confianza · ${group.reclassify} a reclasificar`}
      actions={<ToneBadge tone={HEALTH_TONE[health]}>{HEALTH_LABEL[health]}</ToneBadge>}
    >
      <div className="rounded-lg border">
        <Table className="table-fixed w-full" aria-label={`Validación de términos de la clase ${group.nizaClass}`}>
          <colgroup>
            <col className="w-[38%]" />
            <col className="w-[14%]" />
            <col className="w-[10%]" />
            <col className="w-[18%]" />
            <col className="w-[20%]" />
          </colgroup>
          <TableHeader>
            <TableRow>
              <TableHead>Término</TableHead>
              <TableHead>Clase sugerida</TableHead>
              <TableHead>Confianza</TableHead>
              <TableHead>Estado</TableHead>
              <TableHead>Observación</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {group.items.map((item) => {
              const state = reviewStateOf(item);
              const rowClass =
                state === 'reclassify'
                  ? 'bg-red-50/60 dark:bg-red-950/30'
                  : state === 'low-confidence'
                    ? 'bg-amber-50/60 dark:bg-amber-950/30'
                    : undefined;
              const sameClass = item.suggestedClass === item.currentClass;
              const showValidityNote = hasClassValidityNote(item);
              return (
                <TableRow key={item.id} className={rowClass}>
                  <TableCell className="align-top whitespace-normal break-words font-medium">
                    <div className="flex items-start gap-1">
                      <span>{item.term}</span>
                      <CopyButton text={item.term} label={`Copiar "${item.term}"`} />
                    </div>
                  </TableCell>
                  <TableCell className="align-top whitespace-normal">
                    {state === 'reclassify' ? (
                      <ToneBadge tone="danger">Clase {item.suggestedClass} — reclasificar</ToneBadge>
                    ) : state === 'low-confidence' ? (
                      sameClass ? (
                        <ToneBadge tone="warning">Clase {item.suggestedClass} — confianza baja</ToneBadge>
                      ) : (
                        <ToneBadge tone="warning">Clase {item.suggestedClass} — sin confirmar</ToneBadge>
                      )
                    ) : (
                      <ToneBadge tone="info">Clase {item.suggestedClass}</ToneBadge>
                    )}
                  </TableCell>
                  <TableCell className="align-top">
                    <ScoreBadge score={item.confidence} />
                  </TableCell>
                  <TableCell className="align-top whitespace-normal">
                    <StatusCell item={item} />
                  </TableCell>
                  <TableCell className="align-top whitespace-normal break-words text-sm text-muted-foreground">
                    {showValidityNote ? (
                      <div className="space-y-1">
                        <p>{item.observation}</p>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={async () => {
                            try {
                              await navigator.clipboard.writeText(item.term);
                            } catch {
                              /* ignora fallos de clipboard */
                            }
                          }}
                          className="h-7 gap-1 text-xs"
                          aria-label={`Copiar descripción correcta: ${item.term}`}
                        >
                          <Copy className="size-3" aria-hidden />
                          Copiar descripción correcta
                        </Button>
                      </div>
                    ) : (
                      item.observation ??
                      (state === 'low-confidence'
                        ? 'Confianza por debajo del umbral; el motor no confirma la clase.'
                        : '—')
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </SectionCard>
  );
}

/* -------------------------------- tab ------------------------------------ */

type FilterMode = 'all' | 'issues';

export function NizaTab({ examId, hasAnalysis }: { examId: string; hasAnalysis: boolean }) {
  const query = useNizaValidation(examId, hasAnalysis);
  const [filter, setFilter] = useState<FilterMode>('all');
  const notAnalyzed = query.isError && query.error instanceof ApiError && query.error.code === 'NOT_FOUND';

  const groups = useMemo(() => groupByClass(query.data?.items ?? []), [query.data]);

  const visibleGroups = useMemo(() => {
    if (filter === 'all') return groups;
    return groups
      .map((g) => {
        const issues = g.items.filter(needsReview);
        if (issues.length === 0) return null;
        let lowConfidence = 0;
        let reclassify = 0;
        for (const item of issues) {
          if (reviewStateOf(item) === 'low-confidence') lowConfidence += 1;
          else reclassify += 1;
        }
        return {
          ...g,
          items: issues,
          total: issues.length,
          valid: 0,
          lowConfidence,
          reclassify,
          review: issues.length,
        } satisfies ClassGroup;
      })
      .filter((g): g is ClassGroup => g !== null);
  }, [groups, filter]);

  if (!hasAnalysis || notAnalyzed) {
    return (
      <EmptyState
        title="Sin análisis de IA"
        description="Ejecute el análisis para validar la clasificación de productos y servicios."
        icon={<BrainCircuit className="size-6" />}
      />
    );
  }

  if (query.isLoading) {
    return (
      <div className="space-y-4" aria-busy>
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return <ErrorState message={query.error?.message} onRetry={() => void query.refetch()} />;
  }

  const data = query.data;

  if (data.items.length === 0) {
    return (
      <EmptyState
        title="Sin términos declarados"
        description="La solicitud no declara productos ni servicios para validar."
      />
    );
  }

  const totalReview = groups.reduce((acc, g) => acc + g.review, 0);

  return (
    <div className="space-y-6">
      <GlobalSummary data={data} groups={groups} />

      {groups.length > 1 ? <ClassSummaryCards groups={groups} /> : null}

      {totalReview > 0 ? (
        <div className="flex items-center justify-between gap-2">
          <p className="text-sm text-muted-foreground">
            {filter === 'all'
              ? 'Mostrando todos los términos agrupados por clase.'
              : 'Mostrando solo los términos que requieren revisión.'}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setFilter((f) => (f === 'all' ? 'issues' : 'all'))}
            aria-pressed={filter === 'issues'}
          >
            <Filter aria-hidden />
            {filter === 'all' ? 'Solo con problemas' : 'Ver todos'}
          </Button>
        </div>
      ) : null}

      {visibleGroups.length === 0 ? (
        <EmptyState
          title="Sin problemas pendientes"
          description="Todos los términos declarados son válidos en sus clases con confianza suficiente."
          icon={<CheckCircle2 className="size-6 text-green-700 dark:text-green-400" />}
        />
      ) : (
        <div className="space-y-6">
          {visibleGroups.map((group) => (
            <ClassSection key={group.nizaClass} group={group} />
          ))}
        </div>
      )}

      <p className="text-xs text-muted-foreground">
        Basado en la 10.ª edición de la Clasificación de Niza. La corrección de la lista debe realizarse en la solicitud.
      </p>
    </div>
  );
}