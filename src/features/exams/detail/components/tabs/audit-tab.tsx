'use client';

/**
 * Tab Feedback y Auditoría: resume el valor del aprendizaje activo (cada
 * decisión humana alimenta el re-entrenamiento) y presenta la línea de tiempo
 * de eventos de auditoría del expediente en modo solo lectura.
 */
import { CheckCircle2, Pencil, ScrollText, XCircle } from 'lucide-react';
import { Skeleton } from '@/components/ui/skeleton';
import { useExamAudit } from '@/features/exams/hooks';
import { cn } from '@/lib/utils';
import { formatDateTime } from '@/shared/lib/format';
import { ROLE_SHORT_LABELS } from '@/shared/lib/rbac';
import type { AuditAction } from '@/shared/types';
import { EmptyState, ErrorState, SectionCard } from '@/shared/ui/bits';

/** Etiquetas en español de cada acción de auditoría. */
const AUDIT_LABELS: Record<AuditAction, string> = {
  LOGIN: 'Inicio de sesión',
  ANALYSIS_STARTED: 'Análisis iniciado',
  ANALYSIS_COMPLETED: 'Análisis completado',
  DRAFT_GENERATED: 'Borrador generado',
  DRAFT_EDITED: 'Borrador editado',
  FEEDBACK_ACCEPTED: 'Recomendación aceptada',
  FEEDBACK_CORRECTED: 'Recomendación corregida',
  FEEDBACK_REJECTED: 'Recomendación rechazada',
  DECISION_SUBMITTED: 'Decisión registrada',
  MODEL_RETRAINED: 'Modelo re-entrenado',
  MODEL_ACTIVATED: 'Modelo activado',
  MODEL_ROLLBACK: 'Rollback del modelo',
  USER_CREATED: 'Usuario creado',
  USER_UPDATED: 'Usuario actualizado',
  USER_DELETED: 'Usuario eliminado',
  BATCH_UPLOADED: 'Lote procesado',
};

/** Color del punto en la línea de tiempo según la acción. */
const ACTION_DOT_CLASSES: Record<AuditAction, string> = {
  LOGIN: 'bg-slate-400',
  ANALYSIS_STARTED: 'bg-amber-500',
  ANALYSIS_COMPLETED: 'bg-teal-600',
  DRAFT_GENERATED: 'bg-teal-600',
  DRAFT_EDITED: 'bg-teal-600',
  FEEDBACK_ACCEPTED: 'bg-green-600',
  FEEDBACK_CORRECTED: 'bg-amber-500',
  FEEDBACK_REJECTED: 'bg-red-600',
  DECISION_SUBMITTED: 'bg-teal-600',
  MODEL_RETRAINED: 'bg-green-600',
  MODEL_ACTIVATED: 'bg-green-600',
  MODEL_ROLLBACK: 'bg-red-600',
  USER_CREATED: 'bg-slate-400',
  USER_UPDATED: 'bg-slate-400',
  USER_DELETED: 'bg-slate-400',
  BATCH_UPLOADED: 'bg-slate-400',
};

/** Mini ítems informativos del pipeline de aprendizaje activo. */
const ACTIVE_LEARNING_ITEMS = [
  {
    icon: CheckCircle2,
    iconClass: 'text-green-600',
    title: 'Aceptar',
    description: 'Registra la conformidad del examinador con la recomendación de la IA.',
  },
  {
    icon: Pencil,
    iconClass: 'text-amber-500',
    title: 'Corregir',
    description: 'Aporta ejemplos etiquetados para el re-entrenamiento del modelo.',
  },
  {
    icon: XCircle,
    iconClass: 'text-red-600',
    title: 'Rechazar',
    description: 'Identifica falsos positivos y falsos negativos del modelo.',
  },
] as const;

export function AuditTab({ examId }: { examId: string }) {
  const auditQuery = useExamAudit(examId);
  const events = auditQuery.data ?? [];

  return (
    <div className="space-y-6">
      <SectionCard
        title="Retroalimentación y aprendizaje activo"
        description="Cada decisión humana alimenta el re-entrenamiento del modelo"
      >
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {ACTIVE_LEARNING_ITEMS.map(({ icon: Icon, iconClass, title, description }) => (
            <div key={title} className="flex items-start gap-3 rounded-lg border bg-muted/40 p-4">
              <Icon className={cn('mt-0.5 size-5 shrink-0', iconClass)} aria-hidden />
              <div className="min-w-0">
                <p className="text-sm font-medium">{title}</p>
                <p className="text-sm text-muted-foreground">{description}</p>
              </div>
            </div>
          ))}
        </div>
      </SectionCard>

      <SectionCard
        title="Eventos de auditoría del expediente"
        description="Registro cronológico en orden descendente (solo lectura)."
      >
        {auditQuery.isLoading ? (
          <div className="space-y-3" aria-busy="true" aria-label="Cargando eventos de auditoría">
            {Array.from({ length: 5 }).map((_, index) => (
              <Skeleton key={`audit-skeleton-${index}`} className="h-16 w-full" />
            ))}
          </div>
        ) : auditQuery.isError ? (
          <ErrorState message={auditQuery.error?.message} onRetry={() => auditQuery.refetch()} />
        ) : events.length === 0 ? (
          <EmptyState
            title="Sin eventos registrados aún"
            description="Las acciones sobre este expediente aparecerán aquí."
            icon={<ScrollText className="size-6" aria-hidden />}
          />
        ) : (
          <ol
            className="relative max-h-96 overflow-y-auto pr-2 scrollbar-slim"
            aria-label="Línea de tiempo de eventos de auditoría del expediente"
          >
            {events.map((event) => (
              <li key={event.id} className="relative border-l pb-4 pl-6 last:pb-0">
                <span
                  className={cn('absolute left-[-5px] top-1 size-2.5 rounded-full', ACTION_DOT_CLASSES[event.action])}
                  aria-hidden
                />
                <div className="flex flex-col gap-1">
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                    <span className="text-sm font-medium">{AUDIT_LABELS[event.action]}</span>
                    <span className="text-xs text-muted-foreground">{formatDateTime(event.timestamp)}</span>
                  </div>
                  <p className="text-sm text-muted-foreground">
                    <span className="font-medium text-foreground">{event.actor}</span>
                    {` (${ROLE_SHORT_LABELS[event.actorRole]})`}
                  </p>
                  {event.details ? <p className="text-sm text-muted-foreground">{event.details}</p> : null}
                  <p className="font-mono text-xs text-muted-foreground">{event.target}</p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </SectionCard>
    </div>
  );
}
