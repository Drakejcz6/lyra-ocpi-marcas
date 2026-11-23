'use client';

/**
 * Tab Clasificación Niza: validación de los términos declarados contra la
 * 10.ª edición de la Clasificación de Niza, con sugerencias de reclasificación
 * y resumen general de consistencia.
 */
import { BrainCircuit, CheckCircle2, CircleAlert } from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Skeleton } from '@/components/ui/skeleton';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { ApiError } from '@/shared/api/api-error';
import { useNizaValidation } from '@/features/exams/hooks';
import { EmptyState, ErrorState, ScoreBadge, SectionCard, ToneBadge } from '@/shared/ui/bits';

export function NizaTab({ examId, hasAnalysis }: { examId: string; hasAnalysis: boolean }) {
  const query = useNizaValidation(examId, hasAnalysis);
  const notAnalyzed = query.isError && query.error instanceof ApiError && query.error.code === 'NOT_FOUND';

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

  return (
    <div className="space-y-6">
      <SectionCard
        title="Resumen de validación Niza"
        description="Contraste de la lista declarada con la Clasificación de Niza"
        actions={<ScoreBadge score={data.overallConfidence} label="Confianza" />}
      >
        <div className="space-y-4">
          <p className="text-sm leading-relaxed">{data.summary}</p>
          <Alert variant={data.allValid ? 'default' : 'destructive'} role={data.allValid ? 'status' : 'alert'}>
            {data.allValid ? <CheckCircle2 aria-hidden /> : <CircleAlert aria-hidden />}
            <AlertTitle>
              {data.allValid ? 'Clasificación consistente con Niza' : 'Términos con posible reclasificación'}
            </AlertTitle>
            <AlertDescription>
              {data.allValid
                ? 'Todos los términos declarados corresponden a la clase indicada en la solicitud.'
                : 'Revise los términos marcados: la clase sugerida difiere de la clase actual declarada.'}
            </AlertDescription>
          </Alert>
        </div>
      </SectionCard>

      {data.items.length === 0 ? (
        <EmptyState
          title="Sin términos declarados"
          description="La solicitud no declara productos ni servicios para validar."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border scrollbar-slim">
          <Table aria-label="Validación de términos por clase Niza">
            <TableHeader>
              <TableRow>
                <TableHead>Término</TableHead>
                <TableHead>Clase actual</TableHead>
                <TableHead>Clase sugerida</TableHead>
                <TableHead>Confianza</TableHead>
                <TableHead>Estado</TableHead>
                <TableHead>Observación</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.map((item) => {
                const reclassified = item.suggestedClass !== item.currentClass;
                return (
                  <TableRow
                    key={item.id}
                    className={reclassified ? 'bg-amber-50/60 dark:bg-amber-950/30' : undefined}
                  >
                    <TableCell className="font-medium">{item.term}</TableCell>
                    <TableCell>
                      <ToneBadge tone="neutral">Clase {item.currentClass}</ToneBadge>
                    </TableCell>
                    <TableCell>
                      {reclassified ? (
                        <ToneBadge tone="warning">Clase {item.suggestedClass} — revisar</ToneBadge>
                      ) : (
                        <ToneBadge tone="info">Clase {item.suggestedClass}</ToneBadge>
                      )}
                    </TableCell>
                    <TableCell>
                      <ScoreBadge score={item.confidence} />
                    </TableCell>
                    <TableCell>
                      {item.isValid ? (
                        <>
                          <CheckCircle2 className="size-4 text-green-700 dark:text-green-400" aria-hidden />
                          <span className="sr-only">Válido</span>
                        </>
                      ) : (
                        <>
                          <CircleAlert className="size-4 text-red-700 dark:text-red-400" aria-hidden />
                          <span className="sr-only">Revisar</span>
                        </>
                      )}
                    </TableCell>
                    <TableCell className="max-w-md whitespace-normal text-sm text-muted-foreground">
                      {item.observation ?? '—'}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      )}

      <p className="text-xs text-muted-foreground">
        Basado en la 10.ª edición de la Clasificación de Niza. La corrección de la lista debe realizarse en la solicitud.
      </p>
    </div>
  );
}
