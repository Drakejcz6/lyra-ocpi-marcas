'use client';

/**
 * Diálogo de decisión human-in-the-loop para "Corregir" o "Rechazar" la
 * recomendación de la IA. Exige una justificación validada con Zod
 * (decisionFormSchema) y, en el caso de correcciones, admite datos corregidos
 * en texto libre que se envían como { notas: string }.
 */
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from '@/components/ui/form';
import { Textarea } from '@/components/ui/textarea';
import { decisionFormSchema, type DecisionFormValues } from '@/features/exams/schemas';

/** Payload que el diálogo entrega al tab de dictamen. */
export interface DecisionSubmitPayload {
  justification: string;
  correctedData?: Record<string, unknown>;
}

interface DecisionDialogProps {
  mode: 'correct' | 'reject';
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (payload: DecisionSubmitPayload) => void;
  isPending: boolean;
  /** Mensaje de error de la mutación de decisión; se muestra con role="alert". */
  errorMessage?: string | null;
}

/** Textos del diálogo según el modo (nombres inglés, contenido en español). */
const DIALOG_COPY: Record<
  DecisionDialogProps['mode'],
  { title: string; description: string; justificationLabel: string; submitLabel: string }
> = {
  correct: {
    title: 'Corregir la recomendación',
    description:
      'Registre una justificación clara de su corrección: quedará en la auditoría y alimentará el re-entrenamiento del modelo.',
    justificationLabel: 'Justificación de la corrección (obligatoria)',
    submitLabel: 'Registrar corrección',
  },
  reject: {
    title: '¿Rechazar la recomendación?',
    description:
      'Explique por qué la recomendación de la IA es incorrecta: la auditoría y el pipeline de aprendizaje usarán este texto.',
    justificationLabel: 'Justificación del rechazo (obligatoria)',
    submitLabel: 'Registrar rechazo',
  },
};

export function DecisionDialog({
  mode,
  open,
  onOpenChange,
  onSubmit,
  isPending,
  errorMessage,
}: DecisionDialogProps) {
  const [correctedData, setCorrectedData] = useState('');
  const copy = DIALOG_COPY[mode];

  const form = useForm<DecisionFormValues>({
    resolver: zodResolver(decisionFormSchema),
    defaultValues: { justification: '' },
  });

  const handleSubmit = (values: DecisionFormValues): void => {
    onSubmit({
      justification: values.justification.trim(),
      correctedData:
        mode === 'correct' && correctedData.trim() ? { notas: correctedData.trim() } : undefined,
    });
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!isPending) onOpenChange(next);
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{copy.title}</DialogTitle>
          <DialogDescription>{copy.description}</DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(handleSubmit)} className="space-y-4" noValidate>
            <FormField
              control={form.control}
              name="justification"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>{copy.justificationLabel}</FormLabel>
                  <FormControl>
                    <Textarea rows={4} {...field} aria-label={copy.justificationLabel} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            {mode === 'correct' ? (
              <FormItem>
                <FormLabel htmlFor="decision-corrected-data">Datos corregidos (opcional, texto libre)</FormLabel>
                <Textarea
                  id="decision-corrected-data"
                  rows={3}
                  value={correctedData}
                  onChange={(event) => setCorrectedData(event.target.value)}
                  aria-label="Datos corregidos (opcional, texto libre)"
                />
                <p className="text-xs text-muted-foreground">Se guardarán como notas adjuntas a la corrección.</p>
              </FormItem>
            ) : null}
            {errorMessage ? (
              <p className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive" role="alert">
                {errorMessage}
              </p>
            ) : null}
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => onOpenChange(false)}
                disabled={isPending}
                aria-label="Cancelar y cerrar el diálogo"
              >
                Cancelar
              </Button>
              <Button
                type="submit"
                variant={mode === 'reject' ? 'outline' : 'default'}
                className={
                  mode === 'reject'
                    ? 'border-red-600 text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-400 dark:hover:bg-red-950/40'
                    : undefined
                }
                disabled={isPending}
                aria-label={copy.submitLabel}
              >
                {isPending ? 'Procesando…' : copy.submitLabel}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
