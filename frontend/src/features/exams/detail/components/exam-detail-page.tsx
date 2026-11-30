'use client';

/**
 * Página de Detalle de Examen.
 * Orquesta el encabezado (datos clave + acciones de análisis) y las 7 pestañas.
 *
 * - Reanudación del análisis: `activeJobId` se persiste en sessionStorage
 *   (useActiveJobId) para que recargar la página no pierda el polling.
 * - Si el examen está IN_ANALYSIS pero no hay jobId local, se muestra tarjeta
 *   indeterminada (no "0 %" engañoso).
 * - Stall detection: si `progress` no cambia en STALL_TIMEOUT_MS (45 s),
 *   se muestra el `stage` real + tiempo transcurrido en ese stage, en lugar
 *   de un mensaje genérico de "silencioso". El umbral cubre el cold start
 *   del motor (15-40 s en Windows) y el batch encoding de Niza.
 * - Race guard: en DONE solo se hace toast + invalidaciones si el job es
 *   posterior al último `lastAnalysisAt` del examen (evita toast de un job
 *   viejo recuperado de sessionStorage).
 */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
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
import {
  useActiveJobId,
  useExam,
  useJobStatus,
  useStartAnalysis,
} from '@/features/exams/hooks';
import { ResumenTab } from '@/features/exams/detail/components/tabs/resumen-tab';
import { InterferencesTab } from '@/features/exams/detail/components/tabs/interferences-tab';
import { NizaTab } from '@/features/exams/detail/components/tabs/niza-tab';
import { DistinctivenessTab } from '@/features/exams/detail/components/tabs/distinctiveness-tab';
import { DocumentsTab } from '@/features/exams/detail/components/tabs/documents-tab';
import { DictamenTab } from '@/features/exams/detail/components/tabs/dictamen-tab';
import { AuditTab } from '@/features/exams/detail/components/tabs/audit-tab';

/**
 * Umbral de stall detection: 45 s. Cubre:
 *  - Cold start del motor (15-40 s en Windows: import torch + sentence-transformers
 *    + carga de pesos). La primera vez que arranca el worker, el primer análisis
 *    lo paga aquí.
 *  - Batch encoding de Niza (2-4 min si el glosario no está precomputado; 0 s si
 *    está precomputado, que es el caso normal en producción).
 *  - Latencias puntuales de la BD o del scoring de interferencias.
 * Un stall real (worker muerto, job huérfano) se detecta igual a los 45 s.
 */
const STALL_TIMEOUT_MS = 45_000;

/** Formatea segundos a "Xs" o "Xm Ys" para mostrar el tiempo transcurrido. */
function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s === 0 ? `${m}m` : `${m}m ${s}s`;
}

export function ExamDetailPage({ examId }: { examId: string }) {
  const queryClient = useQueryClient();
  const examQuery = useExam(examId);
  const startAnalysis = useStartAnalysis(examId);
  const [activeJobId, setActiveJobId] = useActiveJobId(examId);

  const jobQuery = useJobStatus(activeJobId);
  const jobStatus = jobQuery.data?.status;
  const jobResult = jobQuery.data?.result;
  const jobError = jobQuery.data?.error;
  const jobProgress = jobQuery.data?.progress ?? 0;
  const jobStage = jobQuery.data?.stage ?? 'Preparando análisis';
  const jobUpdatedAt = jobQuery.data?.updatedAt;
  const isJobActive = jobStatus === 'QUEUED' || jobStatus === 'RUNNING';

  // --- Stall detection: ¿lleva >STALL_TIMEOUT_MS sin cambiar el progress? ---
  // Guardamos el momento del último cambio de progress Y el último stage
  // conocido para poder mostrarlos al usuario mientras dura el stall.
  const lastProgressRef = useRef<{ value: number; at: number }>({ value: -1, at: 0 });
  const [isStalled, setIsStalled] = useState(false);
  const [, forceTick] = useState(0); // re-render cada 1s para actualizar el reloj

  useEffect(() => {
    if (!isJobActive) {
      setIsStalled(false);
      lastProgressRef.current = { value: -1, at: 0 };
      return;
    }
    const now = Date.now();
    if (jobProgress !== lastProgressRef.current.value) {
      // El progreso cambió: reset del reloj, sin stall.
      lastProgressRef.current = { value: jobProgress, at: now };
      setIsStalled(false);
      return;
    }
    // Sin cambio: comprobar si ya pasó el umbral.
    const elapsed = now - lastProgressRef.current.at;
    if (elapsed > STALL_TIMEOUT_MS) setIsStalled(true);
  }, [isJobActive, jobProgress]);

  // Tick cada 1s para que el "hace Xs" se actualice en vivo durante el stall
  // (y para que la comprobación del umbral se reevalúe aunque `jobProgress`
  // no cambie). Solo corre mientras hay un job activo.
  useEffect(() => {
    if (!isJobActive) return;
    const id = setInterval(() => forceTick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [isJobActive]);

  const stalledSeconds = lastProgressRef.current.at
    ? Math.floor((Date.now() - lastProgressRef.current.at) / 1000)
    : 0;

  // --- Fin del job: race guard + invalidaciones + toast ---
  useEffect(() => {
    if (!activeJobId || !examQuery.data) return;
    if (jobStatus !== 'DONE' && jobStatus !== 'FAILED') return;

    const examAnalyzedAt = examQuery.data.lastAnalysisAt
      ? new Date(examQuery.data.lastAnalysisAt).getTime()
      : 0;
    const jobFinishedAt = jobUpdatedAt ? new Date(jobUpdatedAt).getTime() : 0;
    const isStaleJob = jobFinishedAt > 0 && examAnalyzedAt > jobFinishedAt;
    if (isStaleJob) {
      setActiveJobId(null);
      return;
    }

    if (jobStatus === 'DONE') {
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.all });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      const conf = jobResult?.aiConfidence;
      toast.success(
        conf !== undefined && conf !== null
          ? `Análisis completado. Confianza IA: ${Number(conf).toFixed(1)}%`
          : 'Análisis completado.',
      );
      setActiveJobId(null);
    } else {
      void queryClient.invalidateQueries({ queryKey: queryKeys.exams.detail(examId) });
      toast.error(jobError ?? 'El análisis de IA falló. Intente nuevamente.');
      setActiveJobId(null);
    }
  }, [activeJobId, jobStatus, jobResult?.aiConfidence, jobError, examId, queryClient, jobUpdatedAt, examQuery.data, setActiveJobId]);

  const handleStartAnalysis = () => {
    startAnalysis.mutate(undefined, {
      onSuccess: (data) => {
        setActiveJobId(data.jobId);
        lastProgressRef.current = { value: -1, at: 0 };
        setIsStalled(false);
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
  const isAnalyzing = startAnalysis.isPending || exam.status === 'IN_ANALYSIS' || isJobActive;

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
                  <RefreshCw aria-hidden />{' '}
                  {exam.aiConfidence !== null ? 'Re-ejecutar análisis IA' : 'Ejecutar análisis IA'}
                </>
              )}
            </Button>
          </div>
        }
      />

      {isAnalyzing ? (
        <Card>
          <CardContent className="flex flex-col gap-2">
            {/* Cabecera: siempre mostramos el stage real del backend. */}
            <p className="flex items-center gap-2 text-sm font-medium">
              <BrainCircuit className="size-4 text-primary" aria-hidden />
              <span className="flex-1">
                {isStalled
                  ? <>Procesando: <span className="font-semibold">{jobStage}</span></>
                  : <>{jobStage}…</>}
              </span>
              {!isStalled && (
                <span className="tabular-nums text-muted-foreground">{jobProgress}%</span>
              )}
            </p>

            {isStalled ? (
              <>
                {/* Barra indeterminada (sin value → Radix la pinta como animación). */}
                <Progress aria-label={`Análisis en curso: ${jobStage}`} />
                <p className="text-xs text-muted-foreground">
                  Esta etapa no reporta progreso granular. Lleva{' '}
                  <span className="font-medium">{formatElapsed(stalledSeconds)}</span> en{' '}
                  <span className="font-medium">{jobStage}</span>.
                  {jobStage.toLowerCase().includes('motor') && (
                    <> La primera ejecución tras arrancar el worker carga el modelo de IA en memoria (15–40 s en Windows). Las siguientes serán mucho más rápidas.</>
                  )}
                  {jobStage.toLowerCase().includes('niza') && (
                    <> La clasificación de Niza codifica los términos contra el glosario completo; puede tardar varios minutos la primera vez, pero el precomputado la reduce a segundos.</>
                  )}
                  {' '}Los resultados aparecerán al completarse.
                </p>
              </>
            ) : (
              <>
                <Progress value={jobProgress} aria-label={`Progreso del análisis: ${jobProgress}%`} />
                <p className="text-xs text-muted-foreground">
                  El análisis se ejecuta en segundo plano; puede revisar los datos mientras espera.
                </p>
              </>
            )}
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