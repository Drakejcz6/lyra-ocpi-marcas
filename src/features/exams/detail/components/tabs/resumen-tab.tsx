'use client';

/**
 * Tab Resumen del examen: vista dividida — izquierda datos de la solicitud
 * (expediente, partes, productos, historial), derecha recomendación de la IA
 * con desglose por criterio. La IA nunca decide sola: la decisión es humana.
 */
import type { ReactNode } from 'react';
import { BrainCircuit } from 'lucide-react';
import { Skeleton } from '@/components/ui/skeleton';
import { useAuthStore } from '@/features/auth/auth-store';
import { useDistinctiveness, useInterferences, useNizaValidation } from '@/features/exams/hooks';
import { formatDate, formatDateTime } from '@/shared/lib/format';
import {
  ConfidenceBanner,
  DISTINCTIVENESS_LABELS,
  EmptyState,
  EXAM_STATUS_LABELS,
  InfoRow,
  ScoreBadge,
  SectionCard,
  SIGN_TYPE_LABELS,
  StatusBadge,
  ToneBadge,
} from '@/shared/ui/bits';
import type { ExamDetail } from '@/shared/types';

type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

interface AnalysisMiniCardProps {
  title: string;
  tone: BadgeTone;
  badgeText: string;
  isLoading: boolean;
  children?: ReactNode;
}

/** Mini tarjeta del desglose de IA por criterio (interferencias, Niza, distintividad). */
function AnalysisMiniCard({ title, tone, badgeText, isLoading, children }: AnalysisMiniCardProps) {
  return (
    <div className="flex flex-col gap-2 rounded-lg border p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</p>
        {!isLoading && <ToneBadge tone={tone}>{badgeText}</ToneBadge>}
      </div>
      {isLoading ? (
        <Skeleton className="size-24" aria-hidden />
      ) : (
        <div className="space-y-1.5">{children}</div>
      )}
    </div>
  );
}

export function ResumenTab({ exam }: { exam: ExamDetail }) {
  const user = useAuthStore((s) => s.user);
  const roleCanAutoApprove = user?.role !== 'EXAMINER';
  const hasAnalysis = exam.aiConfidence !== null;

  const interferencesQuery = useInterferences(exam.id, hasAnalysis);
  const nizaQuery = useNizaValidation(exam.id, hasAnalysis);
  const distinctivenessQuery = useDistinctiveness(exam.id, hasAnalysis);

  const interferenceCount = interferencesQuery.data?.length ?? 0;
  const topScore = interferencesQuery.data?.[0]?.score;
  const interTone: BadgeTone = interferencesQuery.isError
    ? 'neutral'
    : interferenceCount === 0 || (topScore ?? 0) < 55
      ? 'success'
      : (topScore ?? 0) >= 75
        ? 'danger'
        : 'warning';
  const interBadge = interferencesQuery.isError
    ? 'N/D'
    : interferenceCount === 0
      ? 'Sin casos'
      : (topScore ?? 0) >= 75
        ? 'Riesgo alto'
        : (topScore ?? 0) >= 55
          ? 'Riesgo medio'
          : 'Riesgo bajo';

  const nizaData = nizaQuery.data;
  const distData = distinctivenessQuery.data;
  const distLevel = distData?.level;

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {/* Izquierda: solicitud */}
      <div className="space-y-6">
        <SectionCard title="Datos de la solicitud" description="Expediente y partes">
          <dl>
            <InfoRow label="Expediente">
              <span className="font-mono">{exam.fileNumber}</span>
            </InfoRow>
            <InfoRow label="Fecha de presentación">{formatDate(exam.filedAt)}</InfoRow>
            <InfoRow label="Tipo de signo">
              <ToneBadge tone="info">{SIGN_TYPE_LABELS[exam.signType]}</ToneBadge>
            </InfoRow>
            <InfoRow label="Signo solicitado">
              <p className="font-semibold">{exam.sign.name}</p>
              {exam.sign.figurativeUrl ? (
                <img
                  src={exam.sign.figurativeUrl}
                  alt={`Representación gráfica del signo ${exam.trademarkName}`}
                  className="mt-2 max-h-40 w-full rounded border object-contain"
                />
              ) : null}
            </InfoRow>
            <InfoRow label="Descripción del signo">
              <p className="whitespace-pre-wrap leading-relaxed">{exam.sign.description}</p>
            </InfoRow>
            <InfoRow label="Titular">
              <p className="font-medium">{exam.applicant.name}</p>
              <div className="mt-1 space-y-0.5 text-sm text-muted-foreground">
                <p>NIT/CI: {exam.applicant.taxId}</p>
                <p>{exam.applicant.address}</p>
                <p>{exam.applicant.country}</p>
                {exam.applicant.phone ? <p>Teléfono: {exam.applicant.phone}</p> : null}
                {exam.applicant.email ? <p>Correo: {exam.applicant.email}</p> : null}
              </div>
            </InfoRow>
            <InfoRow label="Representante">
              {exam.representative ? (
                <div className="space-y-0.5">
                  <p className="font-medium">{exam.representative.name}</p>
                  <p className="text-sm text-muted-foreground">{exam.representative.firm}</p>
                  <p className="text-sm text-muted-foreground">
                    Poder {exam.representative.powerNumber} otorgado el {formatDate(exam.representative.powerDate)}
                  </p>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">La solicitud no declara representante</p>
              )}
            </InfoRow>
          </dl>
        </SectionCard>

        <SectionCard title="Productos y servicios declarados" description="Lista presentada por el solicitante">
          {exam.products.length === 0 ? (
            <p className="text-sm text-muted-foreground">La solicitud no declara productos ni servicios.</p>
          ) : (
            <ul
              className="max-h-48 space-y-2 overflow-y-auto scrollbar-slim"
              aria-label="Productos y servicios declarados"
            >
              {exam.products.map((product, index) => (
                <li key={`${product.term}-${index}`} className="flex items-center justify-between gap-3 text-sm">
                  <span className="min-w-0 flex-1">{product.term}</span>
                  <ToneBadge tone="neutral">Clase {product.nizaClass}</ToneBadge>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title="Historial del expediente" description="Movimientos y responsables">
          <ol className="max-h-56 space-y-3 overflow-y-auto scrollbar-slim" aria-label="Historial del expediente">
            {exam.history.map((event, index) => (
              <li key={`${event.timestamp}-${index}`} className="flex gap-3">
                <span className="mt-1.5 size-2 shrink-0 rounded-full bg-primary" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{EXAM_STATUS_LABELS[event.status]}</p>
                  <p className="text-xs text-muted-foreground">
                    {event.actor}
                    {event.note ? ` — ${event.note}` : ''}
                  </p>
                  <p className="text-xs text-muted-foreground">{formatDateTime(event.timestamp)}</p>
                </div>
              </li>
            ))}
          </ol>
        </SectionCard>
      </div>

      {/* Derecha: recomendación de la IA */}
      <div className="space-y-6">
        <SectionCard
          title="Recomendación de la IA"
          description="La IA nunca decide sola: la decisión final es del examinador"
        >
          <div className="space-y-4">
            <ConfidenceBanner confidence={exam.aiConfidence} roleCanAutoApprove={roleCanAutoApprove} />
            <div className="flex flex-wrap items-center gap-3">
              <ScoreBadge score={exam.aiConfidence} label="Score global" />
              <StatusBadge status={exam.status} />
              {exam.lastAnalysisAt ? (
                <span className="text-xs text-muted-foreground">
                  Último análisis: {formatDateTime(exam.lastAnalysisAt)}
                </span>
              ) : null}
            </div>
          </div>
        </SectionCard>

        {hasAnalysis ? (
          <div className="grid gap-4 sm:grid-cols-3">
            <AnalysisMiniCard
              title="Interferencias"
              tone={interTone}
              badgeText={interBadge}
              isLoading={interferencesQuery.isLoading}
            >
              {interferencesQuery.isError ? (
                <p className="text-xs text-muted-foreground">No disponible.</p>
              ) : (
                <>
                  <p className="text-2xl font-semibold tabular-nums">{interferenceCount}</p>
                  <p className="text-xs text-muted-foreground">casos detectados</p>
                  {interferenceCount > 0 && topScore !== undefined ? (
                    <ScoreBadge score={topScore} label="Mayor similitud" className="text-xs" />
                  ) : null}
                </>
              )}
            </AnalysisMiniCard>

            <AnalysisMiniCard
              title="Clasificación Niza"
              tone={nizaQuery.isError ? 'neutral' : nizaData?.allValid ? 'success' : 'warning'}
              badgeText={nizaQuery.isError ? 'N/D' : nizaData ? (nizaData.allValid ? 'Consistente' : 'Revisar') : '…'}
              isLoading={nizaQuery.isLoading}
            >
              {nizaQuery.isError ? (
                <p className="text-xs text-muted-foreground">No disponible.</p>
              ) : (
                <ScoreBadge score={nizaData?.overallConfidence} label="Confianza" className="text-xs" />
              )}
            </AnalysisMiniCard>

            <AnalysisMiniCard
              title="Distintividad"
              tone={
                distinctivenessQuery.isError || !distLevel
                  ? 'neutral'
                  : distLevel === 'HIGH'
                    ? 'success'
                    : distLevel === 'MEDIUM'
                      ? 'warning'
                      : 'danger'
              }
              badgeText={distinctivenessQuery.isError ? 'N/D' : distLevel ? DISTINCTIVENESS_LABELS[distLevel] : '…'}
              isLoading={distinctivenessQuery.isLoading}
            >
              {distinctivenessQuery.isError ? (
                <p className="text-xs text-muted-foreground">No disponible.</p>
              ) : (
                <ScoreBadge score={distData?.confidence} label="Confianza" className="text-xs" />
              )}
            </AnalysisMiniCard>
          </div>
        ) : (
          <EmptyState
            title="Análisis de IA no ejecutado"
            description="Use el botón «Ejecutar análisis IA» del encabezado para generar interferencias, validación Niza y distintividad."
            icon={<BrainCircuit className="size-6" />}
          />
        )}

        {exam.notes ? (
          <SectionCard title="Notas del expediente">
            <p className="whitespace-pre-wrap text-sm leading-relaxed">{exam.notes}</p>
          </SectionCard>
        ) : null}
      </div>
    </div>
  );
}
