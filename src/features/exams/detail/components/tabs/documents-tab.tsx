'use client';

/**
 * Tab Documentación: previsualización del documento de poder con los campos
 * detectados por OCR resaltados, datos extraídos, texto reconocido y
 * validaciones de documentación (incluida la coherencia de fechas).
 */
import { useState } from 'react';
import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Label } from '@/components/ui/label';
import { Skeleton } from '@/components/ui/skeleton';
import { Switch } from '@/components/ui/switch';
import { usePowerValidation } from '@/features/exams/hooks';
import { formatDate } from '@/shared/lib/format';
import { ErrorState, InfoRow, ScoreBadge, SectionCard } from '@/shared/ui/bits';
import type { ExamDetail } from '@/shared/types';

export function DocumentsTab({ examId, exam }: { examId: string; exam: ExamDetail }) {
  const query = usePowerValidation(examId, true);
  const [highlightFields, setHighlightFields] = useState(true);

  if (query.isLoading) {
    return (
      <div className="grid gap-6 lg:grid-cols-5" aria-busy>
        <Skeleton className="h-96 w-full lg:col-span-3" />
        <div className="space-y-4 lg:col-span-2">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
      </div>
    );
  }

  if (query.isError || !query.data) {
    return <ErrorState message={query.error?.message} onRetry={() => void query.refetch()} />;
  }

  const power = query.data;

  const powerDateMs = new Date(power.fields.powerDate).getTime();
  const filedAtMs = new Date(exam.filedAt).getTime();
  const powerDateAfterFiling =
    !Number.isNaN(powerDateMs) && !Number.isNaN(filedAtMs) && powerDateMs > filedAtMs;

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      {/* Izquierda: previsualización del documento */}
      <div className="lg:col-span-3">
        <SectionCard
          title={`Documento de poder — ${power.documentName}`}
          description="Previsualización del documento digitalizado del expediente"
          contentClassName="space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Switch
                id="highlight-ocr"
                checked={highlightFields}
                onCheckedChange={setHighlightFields}
                aria-label="Resaltar campos detectados por OCR"
              />
              <Label htmlFor="highlight-ocr" className="text-sm">
                Resaltar campos OCR
              </Label>
            </div>
            <ScoreBadge score={power.ocrConfidence} label="Confianza OCR" />
          </div>

          <div className="relative overflow-hidden rounded-lg border">
            <img
              src={power.documentUrl}
              alt="Previsualización del documento de poder"
              className="w-full"
              loading="lazy"
            />
            {highlightFields && power.boundingBoxes.length > 0 ? (
              <div className="absolute inset-0">
                {power.boundingBoxes.map((box, index) => (
                  <div
                    key={`${box.field}-${index}`}
                    role="img"
                    aria-label={`Campo ${box.label}, confianza ${Math.round(box.confidence * 100)}%`}
                    title={`${box.label} (${Math.round(box.confidence * 100)}%)`}
                    className="absolute border-2 border-dashed border-teal-700 bg-teal-500/10"
                    style={{
                      left: `${box.x}%`,
                      top: `${box.y}%`,
                      width: `${box.width}%`,
                      height: `${box.height}%`,
                    }}
                  >
                    <span className="absolute -top-2 left-0 rounded bg-teal-700 px-1 text-[10px] text-white">
                      {box.label}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </SectionCard>
      </div>

      {/* Derecha: datos extraídos y validaciones */}
      <div className="space-y-4 lg:col-span-2">
        <SectionCard title="Campos detectados por OCR">
          <dl>
            <InfoRow label="Poderdante">{power.fields.holderName}</InfoRow>
            <InfoRow label="Apoderado">{power.fields.representativeName}</InfoRow>
            <InfoRow label="No. de expediente del poder">
              <span className="font-mono">{power.fields.powerNumber}</span>
            </InfoRow>
            <InfoRow label="Fecha del poder">{formatDate(power.fields.powerDate)}</InfoRow>
            <InfoRow label="Vigencia">
              {power.fields.validUntil ? formatDate(power.fields.validUntil) : 'No detectada'}
            </InfoRow>
          </dl>
        </SectionCard>

        <SectionCard title="Texto reconocido (OCR)">
          <pre className="max-h-48 overflow-y-auto scrollbar-slim whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">
            {power.ocrText}
          </pre>
        </SectionCard>

        <SectionCard title="Validaciones de documentación" contentClassName="space-y-3">
          {power.issues.length === 0 ? (
            <Alert
              role="status"
              className="border-green-200 bg-green-50 text-green-900 dark:border-green-900 dark:bg-green-950/40 dark:text-green-200 [&>svg]:text-green-700 dark:[&>svg]:text-green-400"
            >
              <CheckCircle2 aria-hidden />
              <AlertTitle>Documentación válida</AlertTitle>
              <AlertDescription>No se detectaron incidencias en el poder otorgado.</AlertDescription>
            </Alert>
          ) : (
            power.issues.map((issue, index) => (
              <Alert
                key={`${issue.field}-${index}`}
                role="alert"
                variant={issue.severity === 'ERROR' ? 'destructive' : 'default'}
                className={
                  issue.severity === 'WARNING'
                    ? 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200 [&>svg]:text-amber-700 dark:[&>svg]:text-amber-400'
                    : undefined
                }
              >
                <AlertTriangle aria-hidden />
                <AlertTitle>{issue.severity === 'ERROR' ? 'Error en el poder' : 'Advertencia en el poder'}</AlertTitle>
                <AlertDescription>{issue.message}</AlertDescription>
              </Alert>
            ))
          )}

          {powerDateAfterFiling ? (
            <Alert variant="destructive" role="alert">
              <ShieldAlert aria-hidden />
              <AlertTitle>Coherencia de fechas</AlertTitle>
              <AlertDescription>
                La fecha del poder es posterior a la fecha de presentación de la solicitud ({formatDate(exam.filedAt)}
                ): verifique el expediente.
              </AlertDescription>
            </Alert>
          ) : null}
        </SectionCard>
      </div>
    </div>
  );
}
