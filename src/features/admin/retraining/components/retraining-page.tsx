'use client';

/**
 * Página de Re-entrenamiento manual (solo Administrador): lanza un ciclo de
 * aprendizaje activo con la retroalimentación de los examinadores y sigue
 * el progreso del job con polling automático.
 */
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { BrainCircuit, Info, Play } from 'lucide-react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from '@/components/ui/form';
import { Progress } from '@/components/ui/progress';
import { Skeleton } from '@/components/ui/skeleton';
import { Textarea } from '@/components/ui/textarea';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { EmptyState, ErrorState, MODEL_VERSION_LABELS, PageHeader, SectionCard, ToneBadge } from '@/shared/ui/bits';
import { formatDate } from '@/shared/lib/format';
import { normalizeError } from '@/shared/api/api-error';
import { retrainSchema, type RetrainFormValues } from '@/features/admin/schemas';
import { useModelVersions, useRetrain, useRetrainJob } from '@/features/admin/hooks';
import type { ModelVersionStatus } from '@/shared/types';

type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

const STATUS_TONES: Record<ModelVersionStatus, BadgeTone> = {
  ACTIVE: 'success',
  SHADOW: 'warning',
  ARCHIVED: 'neutral',
};

/** Página de re-entrenamiento manual con seguimiento de progreso. */
export function RetrainingPage() {
  const queryClient = useQueryClient();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);

  const form = useForm<RetrainFormValues>({
    resolver: zodResolver(retrainSchema),
    defaultValues: { reason: '' },
  });

  const retrain = useRetrain();
  const job = useRetrainJob(jobId);
  const versions = useModelVersions();

  // Reacciona a la finalización del job sin hacer setState durante el render.
  // El cierre se difiere un tick para no llamar setState de forma síncrona
  // dentro del cuerpo del efecto (regla react-hooks/set-state-in-effect).
  useEffect(() => {
    const status = job.data?.status;
    if (status !== 'DONE' && status !== 'FAILED') return;
    const finalizeTimer = setTimeout(() => {
      if (status === 'DONE') {
        toast.success('Re-entrenamiento completado. Revise la nueva versión en «Versiones del modelo».');
        void queryClient.invalidateQueries({ queryKey: ['admin', 'model-versions'] });
        form.reset({ reason: '' });
      } else {
        toast.error(job.data?.error ?? 'El re-entrenamiento falló. Revise el motivo e intente nuevamente.');
      }
      setJobId(null);
    }, 0);
    return () => clearTimeout(finalizeTimer);
  }, [job.data, queryClient, form]);

  // Valida el formulario y abre la confirmación antes de mutar.
  const requestStart = form.handleSubmit(() => {
    setConfirmOpen(true);
  });

  // Ejecuta la mutación al confirmar el diálogo.
  const launchRetrain = form.handleSubmit((values: RetrainFormValues) => {
    retrain.mutate(values.reason.trim() || undefined, {
      onSuccess: (result) => {
        setConfirmOpen(false);
        setJobId(result.jobId);
      },
      onSettled: () => setConfirmOpen(false),
    });
  });

  const jobState = job.data?.status;
  const jobTone: BadgeTone = jobState === 'DONE' ? 'success' : jobState === 'FAILED' ? 'danger' : 'warning';
  const jobLabel =
    jobState === 'DONE' ? 'Completado' : jobState === 'FAILED' ? 'Fallido' : 'En curso';

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Re-entrenamiento manual"
        description="Ejecute un ciclo de aprendizaje activo con la retroalimentación de los examinadores"
        icon={<BrainCircuit className="size-5" aria-hidden />}
      />

      <Alert role="note">
        <Info aria-hidden />
        <AlertDescription>
          En producción el proceso puede tardar varios minutos. El sistema usa los casos etiquetados por
          examinadores (aceptar/corregir/rechazar) como conjunto de entrenamiento.
        </AlertDescription>
      </Alert>

      <SectionCard
        title="Iniciar re-entrenamiento"
        description="El sistema creará una versión candidata en evaluación sombra a partir del ciclo actual"
      >
        <Form {...form}>
          <form onSubmit={(event) => { event.preventDefault(); void requestStart(); }} className="flex flex-col gap-4" noValidate>
            <FormField
              control={form.control}
              name="reason"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Motivo (opcional)</FormLabel>
                  <FormControl>
                    <Textarea rows={3} placeholder="Ej: deriva detectada en clase 33" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <div>
              <Button
                type="submit"
                disabled={retrain.isPending || jobId !== null}
                aria-label="Iniciar re-entrenamiento"
              >
                <Play aria-hidden /> Iniciar re-entrenamiento
              </Button>
            </div>
          </form>
        </Form>
      </SectionCard>

      {jobId !== null ? (
        <SectionCard title="Progreso del re-entrenamiento" description="El estado se actualiza automáticamente cada 2 segundos">
          {job.isLoading ? (
            <Skeleton className="h-16 w-full" aria-hidden />
          ) : job.isError ? (
            <ErrorState message={normalizeError(job.error).message} onRetry={() => void job.refetch()} />
          ) : job.data ? (
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <ToneBadge tone={jobTone}>{jobLabel}</ToneBadge>
                <span className="text-sm font-medium tabular-nums">{job.data.progress}%</span>
              </div>
              <Progress value={job.data.progress} aria-label="Progreso del re-entrenamiento" />
              {job.data.stage ? <p className="text-sm text-muted-foreground">{job.data.stage}</p> : null}
            </div>
          ) : null}
        </SectionCard>
      ) : null}

      <SectionCard
        title="Últimas versiones entrenadas"
        description="Resumen de las versiones registradas y sus métricas"
      >
        {versions.isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={`version-skeleton-${i}`} className="h-14 w-full" aria-hidden />
            ))}
          </div>
        ) : versions.isError ? (
          <ErrorState message={normalizeError(versions.error).message} onRetry={() => void versions.refetch()} />
        ) : versions.data && versions.data.length > 0 ? (
          <div className="max-h-56 space-y-2 overflow-y-auto scrollbar-slim">
            {[...versions.data]
              .sort((a, b) => new Date(b.trainedAt).getTime() - new Date(a.trainedAt).getTime())
              .map((version) => (
                <div
                  key={version.id}
                  className="flex flex-col gap-1 rounded-lg border p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-medium">{version.version}</span>
                    <ToneBadge tone={STATUS_TONES[version.status]}>{MODEL_VERSION_LABELS[version.status]}</ToneBadge>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
                    <span>{formatDate(version.trainedAt)}</span>
                    <span className="tabular-nums">
                      P {Math.round(version.metrics.precision * 100)}% · R {Math.round(version.metrics.recall * 100)}% · F1{' '}
                      {Math.round(version.metrics.f1 * 100)}%
                    </span>
                  </div>
                </div>
              ))}
          </div>
        ) : (
          <EmptyState
            title="Sin versiones entrenadas"
            description="Aún no se ha entrenado ninguna versión del modelo."
          />
        )}
      </SectionCard>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={(open) => {
          if (!retrain.isPending) setConfirmOpen(open);
        }}
        title="¿Iniciar el re-entrenamiento?"
        description="Se creará una nueva versión candidata en evaluación sombra. Podrá activarla desde «Versiones del modelo»."
        confirmLabel="Iniciar"
        tone="default"
        isPending={retrain.isPending}
        onConfirm={() => void launchRetrain()}
      />
    </div>
  );
}
