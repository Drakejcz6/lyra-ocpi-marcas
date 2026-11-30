'use client';

/**
 * Componentes presentacionales compartidos de la app OCPI.
 * No conocen endpoints ni clientes API (SRP).
 *
 * Defensa en profundidad de escalas: `ScoreBadge` y `ConfidenceBanner`
 * normalizan internamente cualquier valor ≤1 como 0.0-1.0 -> 0-100. El
 * `http-client` ya normaliza en el boundary de la API, pero esta defensa
 * evita que un endpoint nuevo (o un mock) que olvide la normalización
 * muestre "0.87%" en vez de "87%". Ver `shared/api/http-client.ts` para la
 * documentación de la regla.
 */
import type { ComponentProps, ReactNode } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  CircleAlert,
  Inbox,
  RotateCcw,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { cn } from '@/lib/utils';
import type {
  DistinctivenessLevel,
  ExamStatus,
  ModelVersionStatus,
  DictamenRecommendation,
} from '@/shared/types';

/* ----------------------------- etiquetas ES ------------------------------ */

export const EXAM_STATUS_LABELS: Record<ExamStatus, string> = {
  PENDING: 'Pendiente',
  QUEUED: 'En cola',
  IN_ANALYSIS: 'En análisis',
  AI_COMPLETED: 'Análisis completado',
  IN_REVIEW: 'En revisión',
  APPROVED: 'Aprobada',
  REJECTED: 'Denegada',
  OBSERVED: 'Con observaciones',
};

export const EXAM_STATUS_TONE: Record<ExamStatus, 'neutral' | 'warning' | 'info' | 'success' | 'danger' | 'violet'> = {
  PENDING: 'neutral',
  QUEUED: 'neutral',
  IN_ANALYSIS: 'warning',
  AI_COMPLETED: 'info',
  IN_REVIEW: 'violet',
  APPROVED: 'success',
  REJECTED: 'danger',
  OBSERVED: 'warning',
};

export const SIGN_TYPE_LABELS: Record<string, string> = {
  WORD: 'Denominativa',
  FIGURATIVE: 'Gráfica',
  MIXED: 'Mixta',
  THREE_D: 'Tridimensional',
  SOUND: 'Sonora',
};

export const SIMILARITY_LABELS: Record<string, string> = {
  VISUAL: 'Visual',
  PHONETIC: 'Fonética',
  SEMANTIC: 'Semántica',
  CONCEPTUAL: 'Conceptual',
};

export const DISTINCTIVENESS_LABELS: Record<DistinctivenessLevel, string> = {
  HIGH: 'Distintividad alta',
  MEDIUM: 'Distintividad media',
  LOW: 'Distintividad baja',
  NONE: 'Carente de distintividad',
};

export const DICTAMEN_RECOMMENDATION_LABELS: Record<DictamenRecommendation, string> = {
  APPROVE: 'Otorgar',
  REJECT: 'Denegar',
  OBSERVE: 'Con observaciones',
};

export const MODEL_VERSION_LABELS: Record<ModelVersionStatus, string> = {
  ACTIVE: 'Activa',
  SHADOW: 'Evaluación (sombra)',
  ARCHIVED: 'Archivada',
};

/* ----------------------- normalización de escalas ------------------------ */

/**
 * Convierte 0.0-1.0 -> 0-100. Valores >1 se asumen ya en 0-100 y se
 * devuelven sin cambios. Idempotente. Ver `shared/api/http-client.ts`.
 */
function normalizeScore(v: number | null | undefined): number | null {
  if (v === null || v === undefined) return null;
  return v <= 1 ? Math.round(v * 100 * 100) / 100 : v;
}

/* -------------------------------- badges --------------------------------- */

type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

const TONE_CLASSES: Record<Tone, string> = {
  neutral: 'bg-muted text-muted-foreground border-transparent',
  info: 'bg-teal-100 text-teal-900 border-transparent dark:bg-teal-950 dark:text-teal-200',
  success: 'bg-green-100 text-green-900 border-transparent dark:bg-green-950 dark:text-green-200',
  warning: 'bg-amber-100 text-amber-900 border-transparent dark:bg-amber-950 dark:text-amber-200',
  danger: 'bg-red-100 text-red-900 border-transparent dark:bg-red-950 dark:text-red-200',
  violet: 'bg-purple-100 text-purple-900 border-transparent dark:bg-purple-950 dark:text-purple-200',
};

export function ToneBadge({ tone = 'neutral', className, children, ...rest }: ComponentProps<typeof Badge> & { tone?: Tone }) {
  return (
    <Badge className={cn(TONE_CLASSES[tone], className)} {...rest}>
      {children}
    </Badge>
  );
}

/** Badge de estado de examen en español. */
export function StatusBadge({ status, className }: { status: ExamStatus; className?: string }) {
  const tone = EXAM_STATUS_TONE[status];
  const withPulse = status === 'IN_ANALYSIS';
  return (
    <ToneBadge tone={tone} className={className}>
      {withPulse && <span className="mr-1 inline-block size-1.5 animate-pulse rounded-full bg-current" aria-hidden />}
      {EXAM_STATUS_LABELS[status]}
    </ToneBadge>
  );
}

/**
 * Score/confianza 0-100 con semáforo: <70 rojo, 70-90 ámbar, >90 verde.
 * Acepta 0.0-1.0 y normaliza internamente (defensa ante endpoints que
 * olviden la conversión; el http-client ya normaliza en el boundary).
 * Accesibilidad: `role="img"` + `aria-label` con la lectura del nivel de
 * confianza para que lectores de pantalla expresen el semáforo (el texto
 * visible "82%" por sí solo no comunica la política de revisión).
 */
export function ScoreBadge({
  score,
  label,
  className,
}: {
  score: number | null | undefined;
  label?: string;
  className?: string;
}) {
  const normalized = normalizeScore(score);
  if (normalized === null) {
    return (
      <ToneBadge tone="neutral" className={className} role="img" aria-label="Sin análisis de IA">
        Sin análisis
      </ToneBadge>
    );
  }
  const tone: Tone = normalized > 90 ? 'success' : normalized >= 70 ? 'warning' : 'danger';
  const levelDescription =
    normalized > 90
      ? 'Confianza alta'
      : normalized >= 70
        ? 'Confianza media — revisión recomendada'
        : 'Confianza baja — revisión obligatoria';
  return (
    <ToneBadge
      tone={tone}
      className={cn('tabular-nums font-semibold', className)}
      role="img"
      aria-label={`${levelDescription}: ${normalized}%`}
    >
      {label ? `${label}: ` : ''}
      {normalized}%
    </ToneBadge>
  );
}

/* --------------------------- banner de confianza ------------------------- */

export interface ConfidenceBannerProps {
  confidence: number | null | undefined;
  roleCanAutoApprove?: boolean;
  className?: string;
}

/**
 * Banner de recomendación IA. La IA nunca decide sola:
 * <70% exige revisión humana obligatoria; >90% muestra opción opcional de aprobación.
 * Acepta 0.0-1.0 y normaliza internamente (misma regla que ScoreBadge).
 */
export function ConfidenceBanner({ confidence, roleCanAutoApprove = false, className }: ConfidenceBannerProps) {
  const normalized = normalizeScore(confidence);
  if (normalized === null) {
    return (
      <div className={cn('flex items-start gap-3 rounded-lg border bg-muted p-4 text-sm', className)} role="status">
        <Inbox className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
        <div>
          <p className="font-medium">Aún no existe análisis de IA</p>
          <p className="text-muted-foreground">Ejecute el análisis automático para obtener interferencias, validación Niza y distintividad.</p>
        </div>
      </div>
    );
  }
  if (normalized < 70) {
    return (
      <div className={cn('flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm dark:border-red-900 dark:bg-red-950/40', className)} role="alert">
        <ShieldAlert className="mt-0.5 size-4 shrink-0 text-red-700 dark:text-red-400" aria-hidden />
        <div>
          <p className="font-semibold text-red-800 dark:text-red-300">Revisión humana obligatoria</p>
          <p className="text-red-800/80 dark:text-red-300/80">
            La confianza de la IA es del {normalized}%, por debajo del umbral del 70%. El examen debe resolverse con criterio humano.
          </p>
        </div>
      </div>
    );
  }
  if (normalized <= 90) {
    return (
      <div className={cn('flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm dark:border-amber-900 dark:bg-amber-950/40', className)} role="status">
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700 dark:text-amber-400" aria-hidden />
        <div>
          <p className="font-semibold text-amber-800 dark:text-amber-300">Confianza media ({normalized}%)</p>
          <p className="text-amber-800/80 dark:text-amber-300/80">
            Se recomienda validar cada criterio (interferencias, Niza, distintividad) antes de decidir.
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className={cn('flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4 text-sm dark:border-green-900 dark:bg-green-950/40', className)} role="status">
      <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-green-700 dark:text-green-400" aria-hidden />
      <div>
        <p className="font-semibold text-green-800 dark:text-green-300">Confianza alta ({normalized}%)</p>
        <p className="text-green-800/80 dark:text-green-300/80">
          La recomendación de la IA es coherente con los criterios examinados.
          {roleCanAutoApprove ? ' Existe la opción opcional de aprobación automática, pero la decisión final siempre es humana.' : ' La decisión final es del examinador.'}
        </p>
      </div>
    </div>
  );
}

/* ------------------------------ PageHeader ------------------------------- */

export interface PageHeaderProps {
  title: string;
  description?: string;
  actions?: ReactNode;
  icon?: ReactNode;
  className?: string;
}

export function PageHeader({ title, description, actions, icon, className }: PageHeaderProps) {
  return (
    <div className={cn('flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between', className)}>
      <div className="flex items-start gap-3">
        {icon ? (
          <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary" aria-hidden>
            {icon}
          </div>
        ) : null}
        <div>
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{title}</h1>
          {description ? <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</p> : null}
        </div>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

/* -------------------------------- StatCard ------------------------------- */

export interface StatCardProps {
  title: string;
  value: string | number;
  hint?: string;
  icon?: ReactNode;
  tone?: Tone;
  isLoading?: boolean;
}

export function StatCard({ title, value, hint, icon, tone = 'info', isLoading }: StatCardProps) {
  return (
    <Card className="gap-2 py-4">
      <CardHeader className="px-4">
        <CardDescription className="flex items-center justify-between text-xs font-medium uppercase tracking-wide">
          {title}
          {icon ? <span className={cn('flex size-8 items-center justify-center rounded-md', TONE_CLASSES[tone])} aria-hidden>{icon}</span> : null}
        </CardDescription>
        <CardTitle className="text-2xl tabular-nums">
          {isLoading ? <Skeleton className="h-8 w-16" /> : value}
        </CardTitle>
      </CardHeader>
      {hint ? <CardContent className="px-4 text-xs text-muted-foreground">{hint}</CardContent> : null}
    </Card>
  );
}

/* ------------------------------ SectionCard ------------------------------ */

export interface SectionCardProps {
  title: string;
  description?: string;
  children: ReactNode;
  actions?: ReactNode;
  className?: string;
  contentClassName?: string;
}

export function SectionCard({ title, description, children, actions, className, contentClassName }: SectionCardProps) {
  return (
    <Card className={className}>
      <CardHeader className="flex-row items-start justify-between space-y-0">
        <div className="space-y-1">
          <CardTitle className="text-base">{title}</CardTitle>
          {description ? <CardDescription>{description}</CardDescription> : null}
        </div>
        {actions}
      </CardHeader>
      <CardContent className={contentClassName}>{children}</CardContent>
    </Card>
  );
}

/* -------------------------------- InfoRow -------------------------------- */

export function InfoRow({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-col gap-0.5 border-b py-2 last:border-0 sm:flex-row sm:items-start sm:gap-3', className)}>
      <dt className="w-44 shrink-0 text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="min-w-0 flex-1 text-sm">{children}</dd>
    </div>
  );
}

/* ------------------------------ Empty/Error ------------------------------ */

export interface EmptyStateProps {
  title: string;
  description?: string;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({ title, description, icon, action, className }: EmptyStateProps) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed p-10 text-center', className)}>
      <div className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground" aria-hidden>
        {icon ?? <Inbox className="size-6" />}
      </div>
      <div>
        <p className="font-medium">{title}</p>
        {description ? <p className="mt-1 text-sm text-muted-foreground">{description}</p> : null}
      </div>
      {action}
    </div>
  );
}

export interface ErrorStateProps {
  message?: string;
  onRetry?: () => void;
  className?: string;
}

export function ErrorState({ message, onRetry, className }: ErrorStateProps) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-3 rounded-lg border border-red-200 bg-red-50 p-8 text-center dark:border-red-900 dark:bg-red-950/30', className)} role="alert">
      <CircleAlert className="size-8 text-red-700 dark:text-red-400" aria-hidden />
      <div>
        <p className="font-medium text-red-800 dark:text-red-300">Error al cargar los datos</p>
        <p className="mt-1 text-sm text-red-700/80 dark:text-red-300/80">{message ?? 'Ocurrió un error inesperado. Intente nuevamente.'}</p>
      </div>
      {onRetry ? (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RotateCcw aria-hidden /> Reintentar
        </Button>
      ) : null}
    </div>
  );
}

/* ------------------------------ TrendBadge ------------------------------- */

export function TrendBadge({ value, suffix = '%' }: { value: number; suffix?: string }) {
  const up = value >= 0;
  return (
    <ToneBadge tone={up ? 'success' : 'danger'} className="gap-1 tabular-nums">
      <TrendingUp className={cn('size-3', !up && 'rotate-180')} aria-hidden />
      {up ? '+' : ''}
      {value}
      {suffix}
    </ToneBadge>
  );
}