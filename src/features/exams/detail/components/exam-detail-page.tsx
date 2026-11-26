'use client';

/**
 * Página de Detalle de Examen.
 * Orquesta el encabezado (datos clave + acciones de análisis) y las 7 pestañas:
 * Resumen, Interferencias, Niza, Distintividad, Documentación, Dictamen y Auditoría.
 * La lógica de cada pestaña vive en su propio componente (SRP).
 */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  Bot,
  BrainCircuit,
  CheckCircle2,
  Loader2,
  RefreshCw,
} from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { Separator } from '@/components/ui/separator';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { queryKeys } from '@/shared/api/query-keys';
import { ErrorState, PageHeader, ScoreBadge, StatusBadge } from '@/shared/ui/bits';
import { Skeleton } from '@/components/ui/skeleton';
import { useExam, useJobStatus, useStartAnalysis } from '@/features/exams/hooks';
import { ResumenTab } from '@/features/exams/detail/components/tabs/resumen-tab';
import { InterferencesTab } from '@/features/exams/detail/components/tabs/interferences-tab';
import { NizaTab } from '@/features/exams/detail/components/tabs/niza-tab';
import { DistinctivenessTab } from '@/features/exams/detail/components/tabs/distinctiveness-tab';
import { DocumentsTab } from '@/features/exams/detail/components/tabs/documents-tab';
import { DictamenTab } from '@/features/exams/detail/components/tabs/dictamen-tab';
import { AuditTab } from '@/features/exams/detail/components/tabs/audit-tab';

export function ExamDetailPage({ examId }: { examId: string }) {
  const queryClient = useQueryClient();
  const examQuery = useExam(examId);
  const startAnalysis = useStartAnalysis(examId);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);

  const jobQuery = useJobStatus(activeJobId);

  // Cuando el job termina, refrescar los datos del examen y notificar.
  // (No se limpia activeJobId aquí: el polling se detiene solo al llegar a DONE/FAILED
  // y los efectos no deben llamar a setState de forma síncrona.)
  const jobStatus = jobQuery.data?.status;
  const jobResult = jobQuery.data?.result;
  const jobError = jobQuery.data?.error;
  const isJobActive = jobStatus === 'QUEUED' || jobStatus === 'RUNNING';
  useEffect(() => {
    if (!activeJobId) return;
    if (jobStatus === 'DONE') {
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      toast.success(`Análisis completado. Confianza IA: ${jobResult?.aiConfidence ?? '—'}%`);
    }
    if (jobStatus === 'FAILED') {
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.detail(examId) });
      toast.error(jobError ?? 'El análisis de IA falló. Intente nuevamente.');
    }
  }, [activeJobId, jobStatus, jobResult?.aiConfidence, jobError, examId, queryClient]);

  const handleStartAnalysis = () => {
    startAnalysis.mutate(undefined, {
      onSuccess: (data) => {
        setActiveJobId(data.jobId);
      },
    });
  };

  if (examQuery.isLoading) {
    return (
      <div className="space-y-4" aria-busy>
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (examQuery.isError || !examQuery.data) {
    return <ErrorState message={examQuery.error?.message} onRetry={() => examQuery.refetch()} />;
  }

  const exam = examQuery.data;
  const isAnalyzing =
    startAnalysis.isPending ||
    exam.status === 'IN_ANALYSIS' ||
    isJobActive;
  const progress = jobQuery.data?.progress ?? 0;
  const stage = jobQuery.data?.stage ?? 'Preparando análisis';

  return (
    <div className="space-y-6">
      <Button variant="ghost" size="sm" className="-ml-2" onClick={() => (window.location.hash = '#/exams')}>
        <ArrowLeft aria-hidden /> Volver a la cola
      </Button>

      <PageHeader
        icon={<Bot aria-hidden />}
        title={`${exam.trademarkName}`}
        description={`Expediente ${exam.fileNumber} · Clase Niza ${exam.nizaClass} · ${exam.applicantName}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={exam.status} />
            <ScoreBadge score={exam.aiConfidence} label="Confianza IA" />
            <Button
              onClick={handleStartAnalysis}
              disabled={isAnalyzing || startAnalysis.isPending}
              aria-label="Ejecutar análisis de inteligencia artificial"
            >
              {isAnalyzing || startAnalysis.isPending ? (
                <>
                  <Loader2 className="animate-spin" aria-hidden /> Analizando…
                </>
              ) : (
                <>
                  <RefreshCw aria-hidden /> {exam.aiConfidence !== null ? 'Re-ejecutar análisis IA' : 'Ejecutar análisis IA'}
                </>
              )}
            </Button>
          </div>
        }
      />

      {isAnalyzing ? (
        <Card>
          <CardContent className="flex flex-col gap-2">
            <p className="flex items-center gap-2 text-sm font-medium">
              <BrainCircuit className="size-4 text-primary" aria-hidden />
              {stage}…
              <span className="ml-auto tabular-nums text-muted-foreground">{progress}%</span>
            </p>
            <Progress value={progress} aria-label={`Progreso del análisis: ${progress}%`} />
            <p className="text-xs text-muted-foreground">
              El análisis se ejecuta en segundo plano; puede revisar los datos de la solicitud mientras espera.
            </p>
          </CardContent>
        </Card>
      ) : null}

      <Separator />

      <Tabs defaultValue="resumen" className="space-y-4">
        <TabsList className="flex h-auto w-full flex-wrap justify-start gap-1">
          <TabsTrigger value="resumen">Resumen</TabsTrigger>
          <TabsTrigger value="interferencias">Interferencias</TabsTrigger>
          <TabsTrigger value="niza">Clasificación Niza</TabsTrigger>
          <TabsTrigger value="distintividad">Distintividad</TabsTrigger>
          <TabsTrigger value="documentacion">Documentación</TabsTrigger>
          <TabsTrigger value="dictamen">Dictamen</TabsTrigger>
          <TabsTrigger value="auditoria">Feedback y auditoría</TabsTrigger>
        </TabsList>

        <TabsContent value="resumen" className="mt-0">
          <ResumenTab exam={exam} />
        </TabsContent>
        <TabsContent value="interferencias" className="mt-0">
          <InterferencesTab examId={exam.id} hasAnalysis={exam.aiConfidence !== null} />
        </TabsContent>
        <TabsContent value="niza" className="mt-0">
          <NizaTab examId={exam.id} hasAnalysis={exam.aiConfidence !== null} />
        </TabsContent>
        <TabsContent value="distintividad" className="mt-0">
          <DistinctivenessTab examId={exam.id} hasAnalysis={exam.aiConfidence !== null} />
        </TabsContent>
        <TabsContent value="documentacion" className="mt-0">
          <DocumentsTab examId={exam.id} exam={exam} />
        </TabsContent>
        <TabsContent value="dictamen" className="mt-0">
          <DictamenTab exam={exam} />
        </TabsContent>
        <TabsContent value="auditoria" className="mt-0">
          <AuditTab examId={exam.id} />
        </TabsContent>
      </Tabs>

      <p className="flex items-center gap-2 text-xs text-muted-foreground" role="note">
        <CheckCircle2 className="size-3.5" aria-hidden />
        Toda recomendación de la IA es orientativa: la decisión final corresponde al examinador y se registra en auditoría.
      </p>
    </div>
  );
}
