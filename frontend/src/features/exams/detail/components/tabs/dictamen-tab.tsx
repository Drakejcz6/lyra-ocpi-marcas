'use client';

/**
 * Tab Dictamen: corazón del flujo human-in-the-loop. Presenta el borrador de
 * dictamen generado por la IA (versionado, con score de confianza) editable
 * por el examinador, con guardado de correcciones, regeneración, exportación
 * a PDF y las tres acciones de decisión (aceptar / corregir / rechazar) que
 * retroalimentan el pipeline de aprendizaje activo.
 */
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  Lock,
  Pencil,
  PencilLine,
  RefreshCw,
  Save,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { toast } from 'sonner';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { Textarea } from '@/components/ui/textarea';
import { useAuthStore } from '@/features/auth/auth-store';
import {
  DecisionDialog,
  type DecisionSubmitPayload,
} from '@/features/exams/detail/components/tabs/feedback-dialog';
import { useDecision, useDraft, useFeedback, useGenerateDraft, useUpdateDraft } from '@/features/exams/hooks';
import { dictamenSchema, type DictamenFormValues } from '@/features/exams/schemas';
import { ApiError } from '@/shared/api/api-error';
import { formatDateTime } from '@/shared/lib/format';
import { exportDictamenPdf } from '@/shared/lib/pdf';
import type { DecisionType, DictamenRecommendation, ExamDetail } from '@/shared/types';
import {
  ConfidenceBanner,
  DICTAMEN_RECOMMENDATION_LABELS,
  EmptyState,
  ErrorState,
  ScoreBadge,
  SectionCard,
  StatusBadge,
  ToneBadge,
} from '@/shared/ui/bits';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';

const FORM_ID = 'dictamen-form';

/** Tono del badge según la recomendación del dictamen. */
const RECOMMENDATION_TONE: Record<DictamenRecommendation, 'success' | 'danger' | 'warning'> = {
  APPROVE: 'success',
  REJECT: 'danger',
  OBSERVE: 'warning',
};

/** Un borrador todavía no generado llega como NOT_FOUND (contrato POST/PATCH sin GET). */
function isDraftNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.code === 'NOT_FOUND';
}

export function DictamenTab({ exam }: { exam: ExamDetail }) {
  const user = useAuthStore((s) => s.user);
  const draftQuery = useDraft(exam.id);
  const generateDraft = useGenerateDraft(exam.id);
  const updateDraft = useUpdateDraft(exam.id);
  const decisionMutation = useDecision(exam.id);
  const feedbackMutation = useFeedback(exam.id);

  const [regenerateOpen, setRegenerateOpen] = useState(false);
  const [decisionDialog, setDecisionDialog] = useState<'accept' | 'correct' | 'reject' | null>(null);

  const draft = draftQuery.data;

  const form = useForm<DictamenFormValues>({
    resolver: zodResolver(dictamenSchema),
    // defaultValues solo se leen al montar; si el borrador llega después, el efecto lo sincroniza.
    defaultValues: draft
      ? {
          recommendation: draft.recommendation,
          conclusion: draft.conclusion,
          analysis: draft.analysis,
          legalBasisText: draft.legalBasis.join('\n'),
        }
      : { recommendation: 'APPROVE', conclusion: '', analysis: '', legalBasisText: '' },
  });

  // Re-sincroniza cuando llega un borrador nuevo (regeneración o guardado de otra fuente).
  useEffect(() => {
    if (!draft) return;
    form.reset({
      recommendation: draft.recommendation,
      conclusion: draft.conclusion,
      analysis: draft.analysis,
      legalBasisText: draft.legalBasis.join('\n'),
    });
  }, [draft, form]);

  const { isDirty } = form.formState;
  const isDeciding = decisionMutation.isPending || feedbackMutation.isPending;
  // Hallazgo P2.11: el backend congela el borrador tras una decisión terminal
  // (isFrozen=true); la edición/regeneración se deshabilita en la UI y el
  // backend responde 409 DRAFT_LOCKED como defensa de último recurso.
  const isFrozen = draft?.isFrozen === true;

  /** Guarda las correcciones del examinador (bases legales: una por línea). */
  const onSave = (values: DictamenFormValues): void => {
    updateDraft.mutate({
      conclusion: values.conclusion,
      analysis: values.analysis,
      recommendation: values.recommendation,
      legalBasis: values.legalBasisText.split('\n').map((line) => line.trim()).filter(Boolean),
    });
  };

  /**
   * Registra la decisión del examinador y luego envía la retroalimentación al
   * pipeline de aprendizaje activo. Los hooks ya notifican con toasts.
   */
  const submitDecision = async (
    decision: DecisionType,
    payload?: { justification?: string; correctedData?: Record<string, unknown> },
  ): Promise<void> => {
    try {
      await decisionMutation.mutateAsync({
        decision,
        justification: payload?.justification,
        correctedData: payload?.correctedData,
      });
    } catch {
      return; // El hook ya mostró el error; el diálogo permanece abierto para reintentar.
    }
    try {
      await feedbackMutation.mutateAsync({
        decision,
        justification: payload?.justification,
        aiOutput: draft as unknown as Record<string, unknown>,
        humanDecision: {
          status: decision,
          fecha: new Date().toISOString(),
          examinador: user ? `${user.firstName} ${user.lastName}` : 'desconocido',
        },
      });
    } catch {
      toast.warning('La decisión quedó registrada, pero la retroalimentación no pudo enviarse.');
    }
    setDecisionDialog(null);
  };

  /* ------------------------------- cargando ------------------------------- */
  if (draftQuery.isLoading) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Cargando borrador de dictamen">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-80 w-full" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  /* --------------------------- sin borrador aún --------------------------- */
  if (!draft) {
    const queryError = draftQuery.error;
    if (queryError && !isDraftNotFound(queryError)) {
      return <ErrorState message={queryError.message} onRetry={() => draftQuery.refetch()} />;
    }
    // Si el expediente ya tiene decisión terminal y no hay borrador en caché
    // (fresh load), no ofrecemos "Generar borrador": el backend responde 409
    // DRAFT_LOCKED por integridad del dictamen emitido.
    const hasTerminalDecision = exam.status === 'APPROVED' || exam.status === 'REJECTED';
    if (hasTerminalDecision) {
      return (
        <SectionCard
          title="Dictamen congelado"
          description="El expediente tiene una decisión final registrada."
        >
          <Alert role="status">
            <Lock aria-hidden />
            <AlertTitle>No es posible generar un nuevo borrador</AlertTitle>
            <AlertDescription>
              El examen fue {exam.status === 'APPROVED' ? 'aprobado' : 'rechazado'} y el
              dictamen emitido queda congelado para preservar su integridad legal.
            </AlertDescription>
          </Alert>
        </SectionCard>
      );
    }
    return (
      <SectionCard
        title="Borrador de dictamen"
        description="Human-in-the-loop: la IA redacta el dictamen y el examinador decide."
      >
        <div className="space-y-4">
          {exam.aiConfidence === null ? (
            <Alert
              className="border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
              role="status"
            >
              <AlertTriangle aria-hidden />
              <AlertTitle>Ejecute primero el análisis de IA</AlertTitle>
              <AlertDescription>
                El borrador del dictamen requiere los resultados del análisis (interferencias, clasificación Niza y
                distintividad).
              </AlertDescription>
            </Alert>
          ) : null}
          <EmptyState
            title="Aún no existe borrador"
            description="Genere el borrador con la IA y edítelo antes de decidir."
            icon={<FileText className="size-6" aria-hidden />}
            action={
              <Button
                onClick={() => generateDraft.mutate()}
                disabled={exam.aiConfidence === null || generateDraft.isPending}
                aria-label="Generar borrador de dictamen con la IA"
              >
                {generateDraft.isPending ? (
                  <>
                    <Loader2 className="animate-spin" aria-hidden /> Generando borrador…
                  </>
                ) : (
                  <>
                    <Sparkles aria-hidden /> Generar borrador con IA
                  </>
                )}
              </Button>
            }
          />
        </div>
      </SectionCard>
    );
  }

  /* ----------------------- con borrador disponible ------------------------ */
  return (
    <div className="space-y-6">
      <SectionCard
        title={`Borrador de dictamen — IA v${draft.version}`}
        description="Revise, corrija y valide el texto antes de registrar su decisión."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="submit"
              form={FORM_ID}
              disabled={isFrozen || !isDirty || updateDraft.isPending}
              aria-label="Guardar correcciones del borrador de dictamen"
            >
              {updateDraft.isPending ? (
                <>
                  <Loader2 className="animate-spin" aria-hidden /> Guardando…
                </>
              ) : (
                <>
                  <Save aria-hidden /> Guardar correcciones
                </>
              )}
            </Button>
            <Button
              variant="outline"
              onClick={() => setRegenerateOpen(true)}
              disabled={isFrozen || generateDraft.isPending}
              aria-label="Regenerar el borrador de dictamen con la IA"
            >
              <RefreshCw aria-hidden /> Regenerar borrador
            </Button>
            <Button onClick={() => void exportDictamenPdf(draft, exam, { useBackend: false })}>
              Descargar PDF 
            </Button>
          </div>
        }
      >
        <div className="space-y-4">
          {isFrozen ? (
            <Alert role="status" className="border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
              <Lock aria-hidden />
              <AlertTitle>Dictamen congelado</AlertTitle>
              <AlertDescription>
                El examen tiene una decisión final registrada: el dictamen emitido queda congelado para preservar su
                integridad legal y no admite más ediciones ni regeneraciones.
              </AlertDescription>
            </Alert>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            <ScoreBadge score={draft.confidence} label="Confianza IA" />
            <ToneBadge tone={RECOMMENDATION_TONE[draft.recommendation]}>
              {DICTAMEN_RECOMMENDATION_LABELS[draft.recommendation]}
            </ToneBadge>
            <span className="text-xs text-muted-foreground">Generado: {formatDateTime(draft.generatedAt)}</span>
            {draft.editedAt ? (
              <span className="flex items-center gap-1 text-xs text-muted-foreground">
                <PencilLine className="size-3.5" aria-hidden />
                Editado por {draft.editedBy ?? 'examinador'} — {formatDateTime(draft.editedAt)}
              </span>
            ) : null}
          </div>

          <Form {...form}>
            <form id={FORM_ID} onSubmit={form.handleSubmit(onSave)} className="space-y-4" noValidate>
              <FormField
                control={form.control}
                name="recommendation"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Recomendación</FormLabel>
                    <Select value={field.value} onValueChange={field.onChange} disabled={isFrozen}>
                      <FormControl>
                        <SelectTrigger className="w-full sm:max-w-xs" aria-label="Recomendación del dictamen">
                          <SelectValue placeholder="Seleccione la recomendación" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {(
                          Object.entries(DICTAMEN_RECOMMENDATION_LABELS) as [DictamenRecommendation, string][]
                        ).map(([value, label]) => (
                          <SelectItem key={value} value={value}>
                            {label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormDescription>Cámbiela si su criterio profesional difiere del de la IA.</FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="conclusion"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Conclusión</FormLabel>
                    <FormControl>
                      <Textarea rows={3} {...field} disabled={isFrozen} aria-label="Conclusión del dictamen" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="analysis"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Análisis</FormLabel>
                    <FormControl>
                      <Textarea rows={8} {...field} disabled={isFrozen} aria-label="Análisis del dictamen" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="legalBasisText"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Bases legales (una por línea)</FormLabel>
                    <FormControl>
                      <Textarea rows={4} {...field} disabled={isFrozen} aria-label="Bases legales del dictamen, una por línea" />
                    </FormControl>
                    <FormDescription>Escriba una norma o artículo por línea; se guardarán como lista.</FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </form>
          </Form>
        </div>
      </SectionCard>

      <SectionCard
        title="Decisión del examinador"
        description="Human-in-the-loop: acepte, corrija o rechace la recomendación. Máximo 2 clics."
      >
        <div className="space-y-4">
          <ConfidenceBanner confidence={exam.aiConfidence} roleCanAutoApprove={user?.role !== 'EXAMINER'} />

          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted-foreground">Estado del expediente:</span>
            <StatusBadge status={exam.status} />
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <Button
              variant="outline"
              className="border-green-600 text-green-700 hover:bg-green-50 dark:border-green-900 dark:text-green-400 dark:hover:bg-green-950/40"
              onClick={() => setDecisionDialog('accept')}
              disabled={isDeciding}
              aria-label="Aceptar la recomendación de la IA"
            >
              <CheckCircle2 aria-hidden /> Aceptar recomendación
            </Button>
            <Button
              variant="outline"
              className="border-amber-600 text-amber-700 hover:bg-amber-50 dark:border-amber-900 dark:text-amber-400 dark:hover:bg-amber-950/40"
              onClick={() => setDecisionDialog('correct')}
              disabled={isDeciding}
              aria-label="Corregir la recomendación con una justificación obligatoria"
            >
              <Pencil aria-hidden /> Corregir
            </Button>
            <Button
              variant="outline"
              className="border-red-600 text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-400 dark:hover:bg-red-950/40"
              onClick={() => setDecisionDialog('reject')}
              disabled={isDeciding}
              aria-label="Rechazar la recomendación con una justificación obligatoria"
            >
              <XCircle aria-hidden /> Rechazar recomendación
            </Button>
          </div>

          {decisionMutation.isError ? (
            <p className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive" role="alert">
              {decisionMutation.error.message}
            </p>
          ) : null}

          <p className="text-xs text-muted-foreground" role="note">
            Su decisión se envía al pipeline de aprendizaje activo para re-entrenar el modelo.
          </p>
        </div>
      </SectionCard>

      {/* Confirmación: regenerar el borrador */}
      <ConfirmDialog
        open={regenerateOpen}
        onOpenChange={setRegenerateOpen}
        title="¿Regenerar el borrador?"
        description={`La IA creará una nueva versión (v${draft.version + 1}) a partir del análisis actual. Las ediciones manuales no guardadas se perderán.`}
        confirmLabel="Regenerar"
        onConfirm={() => {
          setRegenerateOpen(false);
          generateDraft.mutate();
        }}
        isPending={generateDraft.isPending}
      />

      {/* Confirmación: aceptar la recomendación */}
      <ConfirmDialog
        open={decisionDialog === 'accept'}
        onOpenChange={(open) => {
          if (!open) setDecisionDialog(null);
        }}
        title="¿Aceptar la recomendación de la IA?"
        description={`Se registrará su aceptación en la auditoría y el examen quedará decidido conforme a la recomendación (${DICTAMEN_RECOMMENDATION_LABELS[draft.recommendation]}).`}
        confirmLabel="Aceptar y registrar"
        onConfirm={() => void submitDecision('accept')}
        isPending={isDeciding}
      />

      {/* Corregir / rechazar con justificación obligatoria */}
      {decisionDialog === 'correct' || decisionDialog === 'reject' ? (
        <DecisionDialog
          mode={decisionDialog}
          open
          onOpenChange={(open) => {
            if (!open) setDecisionDialog(null);
          }}
          onSubmit={(payload: DecisionSubmitPayload) => {
            if (decisionDialog === 'correct' || decisionDialog === 'reject') {
              void submitDecision(decisionDialog, payload);
            }
          }}
          isPending={isDeciding}
          errorMessage={decisionMutation.isError ? decisionMutation.error.message : null}
        />
      ) : null}
    </div>
  );
}
