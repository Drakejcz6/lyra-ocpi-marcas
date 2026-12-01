'use client';

/**
 * Tab Documentación: previsualización del documento de poder con los campos
 * detectados por OCR resaltados, datos extraídos, texto reconocido y
 * validaciones de documentación (incluida la coherencia de fechas).
 *
 * Estados (fix 2026-11):
 *  1. 404 "Validación de poder no disponible" (o `details.exists === false`)
 *     -> formulario de subida (`MissingPowerDocument`).
 *  2. 404 "Examen no encontrado" -> EmptyState "Expediente no disponible".
 *  3. 403 -> EmptyState "Sin permisos".
 *  4. 5xx / red -> ErrorState con reintento.
 *  5. 200 con PDF y OCR correcto -> render normal.
 *
 * Fix 2026-11 (previsualización del PDF):
 *   - Antes se usaba `<img src={documentUrl}>` para CUALQUIER archivo. Los
 *     navegadores no renderizan PDFs dentro de `<img>`, así que un poder en
 *     PDF no se previsualizaba (solo un icono roto).
 *   - Ahora `PdfPreview` detecta PDFs (por extensión) y los renderiza con
 *     `<object type="application/pdf">` usando un **blob URL** (descargado
 *     vía `fetch`). Los blob URLs no llevan `X-Frame-Options: DENY` (que sí
 *     llevan los `/media/...` servidos por Django en DEBUG), por lo que el
 *     embed funciona sin tocar `X_FRAME_OPTIONS` ni nginx.
 *   - Las imágenes (PNG/JPG) siguen con `<img>` + overlays de bounding boxes.
 *   - El toggle "Resaltar campos OCR" se oculta para PDFs (el backend no
 *     devuelve bounding boxes para PDFs, solo para imágenes rasterizadas).
 */
import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  ShieldAlert,
  Upload,
} from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Skeleton } from '@/components/ui/skeleton';
import { Switch } from '@/components/ui/switch';
import { ApiError } from '@/shared/api/api-error';
import { usePowerValidation, useUploadPowerDocument } from '@/features/exams/hooks';
import { formatDate } from '@/shared/lib/format';
import {
  EmptyState,
  ErrorState,
  InfoRow,
  ScoreBadge,
  SectionCard,
  ToneBadge,
} from '@/shared/ui/bits';
import type { ExamDetail, PowerValidation } from '@/shared/types';

const ALLOWED_MIME = new Set(['application/pdf', 'image/png', 'image/jpeg']);
const ALLOWED_ACCEPT = '.pdf,.png,.jpg,.jpeg';
const MAX_SIZE_MB = 10;

/* ------------------------- clasificación del error ---------------------- */

type PowerErrorKind = 'no-power-validation' | 'exam-not-found' | 'forbidden' | 'other';

function classifyPowerError(error: unknown): PowerErrorKind {
  if (!(error instanceof ApiError)) return 'other';
  if (error.code === 'FORBIDDEN') return 'forbidden';
  if (error.code !== 'NOT_FOUND') return 'other';

  const details = error.details as
    | { exists?: boolean; reason?: string; detail?: string }
    | undefined;
  if (details?.exists === false) return 'no-power-validation';
  if (details?.reason === 'NO_POWER_VALIDATION') return 'no-power-validation';

  const msg = (error.message || '').toLowerCase();
  if (msg.includes('validación de poder no disponible')) return 'no-power-validation';
  if (msg.includes('validación de poder')) return 'no-power-validation';
  if (msg.includes('examen no encontrado')) return 'exam-not-found';
  return 'other';
}

function validateClientSide(file: File): string | null {
  if (!ALLOWED_MIME.has(file.type)) {
    return 'Formato no permitido. Use PDF, PNG o JPG.';
  }
  if (file.size > MAX_SIZE_MB * 1024 * 1024) {
    return `El archivo supera el límite de ${MAX_SIZE_MB} MB.`;
  }
  return null;
}

/**
 * True si el backend devolvió una PowerValidation vacía (sin PDF, sin OCR y
 * sin campos). El pipeline de análisis puede crear la fila aunque no se haya
 * subido el poder: en ese caso no tiene sentido pintar la rejilla con "—".
 */
function isEmptyPower(power: PowerValidation): boolean {
  const hasDoc = Boolean(power.documentUrl);
  const hasOcr = Boolean(power.ocrText && power.ocrText.trim().length > 0);
  const f = power.fields;
  const hasFields = Boolean(
    f?.holderName || f?.representativeName || f?.powerNumber || f?.powerDate || f?.validUntil,
  );
  return !hasDoc && !hasOcr && !hasFields;
}

/* ------------------------- detección de tipo --------------------------- */

/** True si la URL apunta a un PDF (ignora query string y hash). */
function isPdfUrl(url: string): boolean {
  const path = url.split('?')[0].split('#')[0].toLowerCase();
  return path.endsWith('.pdf');
}

/* -------------------------- previsualización PDF ----------------------- */

function PdfPreview({ url, name }: { url: string; name: string }) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    let created: string | null = null;
    setLoading(true);
    setError(null);

    // Sin `credentials: 'include'`: el media es público (DEBUG) o servido
    // por nginx (prod). Pedirlo con credenciales obligaría a CORS con
    // `Access-Control-Allow-Credentials: true`, que no está configurado.
    fetch(url)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.blob();
      })
      .then((blob) => {
        if (cancelled) return;
        created = URL.createObjectURL(blob);
        setBlobUrl(created);
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Error desconocido');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [url]);

  if (loading) {
    return <Skeleton className="h-[600px] w-full" />;
  }

  if (error || !blobUrl) {
    return (
      <div className="flex h-[400px] flex-col items-center justify-center gap-3 rounded-lg border bg-muted p-8 text-center">
        <FileText className="size-12 text-muted-foreground" aria-hidden />
        <p className="max-w-sm text-sm text-muted-foreground">
          No se pudo cargar la previsualización del PDF.
          {error ? ` (${error})` : ''}
        </p>
        <Button asChild>
          <a href={url} target="_blank" rel="noopener noreferrer">
            Abrir PDF en nueva pestaña
          </a>
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <object
        data={blobUrl}
        type="application/pdf"
        className="h-[600px] w-full rounded-lg border bg-muted"
        aria-label={`Previsualización del PDF ${name}`}
      >
        <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center">
          <FileText className="size-12 text-muted-foreground" aria-hidden />
          <p className="max-w-sm text-sm text-muted-foreground">
            El navegador no puede mostrar el PDF embebido. Ábrelo o descárgalo
            para verlo completo.
          </p>
          <Button asChild>
            <a href={blobUrl} target="_blank" rel="noopener noreferrer" download={name}>
              Descargar PDF
            </a>
          </Button>
        </div>
      </object>
      <div className="flex justify-end">
        <Button asChild variant="outline" size="sm">
          <a href={url} target="_blank" rel="noopener noreferrer">
            Abrir PDF en nueva pestaña
          </a>
        </Button>
      </div>
    </div>
  );
}

/* ------------------------------- tab ----------------------------------- */

export function DocumentsTab({ examId, exam }: { examId: string; exam: ExamDetail }) {
  const query = usePowerValidation(examId, true);
  const [highlightFields, setHighlightFields] = useState(true);

  const errorKind = query.isError ? classifyPowerError(query.error) : null;

  if (errorKind === 'no-power-validation') {
    return <MissingPowerDocument exam={exam} examId={examId} />;
  }

  if (errorKind === 'exam-not-found') {
    return (
      <EmptyState
        title="Expediente no disponible"
        description="No tiene acceso a este expediente o ya no existe en el sistema. Si cree que es un error, verifique con un supervisor que el expediente esté asignado a su usuario."
        icon={<FileText className="size-6" />}
      />
    );
  }

  if (errorKind === 'forbidden') {
    return (
      <EmptyState
        title="Sin permisos para ver la documentación"
        description="Su rol no tiene acceso a la validación de poder de este expediente. Contacte a un supervisor."
        icon={<ShieldAlert className="size-6" />}
      />
    );
  }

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
    return (
      <ErrorState
        message={query.error?.message}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const power = query.data;
  if (
    typeof power.ocrText !== 'string' ||
    !Array.isArray(power.issues) ||
    !power.fields
  ) {
    return (
      <ErrorState
        message="El servidor devolvió una respuesta inesperada al cargar la validación del poder. Verifique que el endpoint de power-validation esté configurado correctamente."
        onRetry={() => void query.refetch()}
      />
    );
  }

  // El backend devuelve 200 con PowerValidation vacío cuando no se subió el
  // poder: mostramos "Sin Poder aportado" en lugar de la rejilla con "—".
  if (isEmptyPower(power)) {
    return <MissingPowerDocument exam={exam} examId={examId} />;
  }

  const isPdf = Boolean(power.documentUrl) && isPdfUrl(power.documentUrl);
  const hasImage = Boolean(power.documentUrl) && !isPdf;

  const powerDateMs = power.fields.powerDate
    ? new Date(power.fields.powerDate).getTime()
    : NaN;
  const filedAtMs = exam.filedAt ? new Date(exam.filedAt).getTime() : NaN;
  const powerDateAfterFiling =
    !Number.isNaN(powerDateMs) &&
    !Number.isNaN(filedAtMs) &&
    powerDateMs > filedAtMs;

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <div className="min-w-0 lg:col-span-3">
        <SectionCard
          title={`Documento de poder — ${power.documentName || 'sin nombre'}`}
          description="Previsualización del documento digitalizado del expediente"
          contentClassName="space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            {/* El toggle de bounding boxes solo aplica a imágenes.
                Para PDF, el backend devuelve `boundingBoxes=[]`. */}
            {hasImage ? (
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
            ) : (
              <span />
            )}
            <ScoreBadge score={power.ocrConfidence} label="Confianza OCR" />
          </div>

          {isPdf ? (
            <PdfPreview
              url={power.documentUrl}
              name={power.documentName || 'documento de poder'}
            />
          ) : hasImage ? (
            <div className="relative overflow-hidden rounded-lg border">
              <img
                src={power.documentUrl}
                alt="Previsualización del documento de poder"
                className="block w-full max-w-full"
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
          ) : (
            <EmptyState
              title="Sin imagen para previsualizar"
              description="El OCR se ejecutó pero el archivo no está disponible para previsualización."
              icon={<FileText className="size-6" />}
            />
          )}
        </SectionCard>
      </div>

      <div className="min-w-0 space-y-4 lg:col-span-2">
        <SectionCard title="Campos detectados por OCR">
          <dl>
            <InfoRow label="Poderdante">
              <span className="break-words">{power.fields.holderName || '—'}</span>
            </InfoRow>
            <InfoRow label="Apoderado">
              <span className="break-words">
                {power.fields.representativeName || '—'}
              </span>
            </InfoRow>
            <InfoRow label="No. de expediente del poder">
              <span className="break-all font-mono">
                {power.fields.powerNumber || '—'}
              </span>
            </InfoRow>
            <InfoRow label="Fecha del poder">
              {power.fields.powerDate ? formatDate(power.fields.powerDate) : '—'}
            </InfoRow>
            <InfoRow label="Vigencia">
              {power.fields.validUntil
                ? formatDate(power.fields.validUntil)
                : 'No detectada'}
            </InfoRow>
          </dl>
        </SectionCard>

        <SectionCard title="Texto reconocido (OCR)">
          {power.ocrText ? (
            <pre className="max-h-48 overflow-y-auto overflow-x-hidden scrollbar-slim whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-xs">
              {power.ocrText}
            </pre>
          ) : (
            <Alert
              role="status"
              className="border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200 [&>svg]:text-amber-700"
            >
              <AlertTriangle aria-hidden />
              <AlertTitle>Sin texto OCR</AlertTitle>
              <AlertDescription className="space-y-1">
                {power.documentUrl
                  ? 'El PDF no contiene texto seleccionable y el OCR no pudo procesarlo. Verifique que Tesseract esté instalado (TESSERACT_CMD en .env) y que el PDF no esté corrupto.'
                  : 'No hay PDF adjunto para procesar. Suba el documento del poder para habilitar el OCR.'}
                {power.issues
                  .filter((i) => i.field === 'ocr_text')
                  .map((i) => (
                    <span key={i.message} className="block text-xs">
                      {i.message}
                    </span>
                  ))}
              </AlertDescription>
            </Alert>
          )}
        </SectionCard>

        <SectionCard title="Validaciones de documentación" contentClassName="space-y-3">
          {power.issues.length === 0 ? (
            <Alert
              role="status"
              className="border-green-200 bg-green-50 text-green-900 dark:border-green-900 dark:bg-green-950/40 dark:text-green-200 [&>svg]:text-green-700 dark:[&>svg]:text-green-400"
            >
              <CheckCircle2 aria-hidden />
              <AlertTitle>Documentación válida</AlertTitle>
              <AlertDescription>
                No se detectaron incidencias en el poder otorgado.
              </AlertDescription>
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
                <AlertTitle>
                  {issue.severity === 'ERROR'
                    ? 'Error en el poder'
                    : 'Advertencia en el poder'}
                </AlertTitle>
                <AlertDescription className="break-words">
                  {issue.message}
                </AlertDescription>
              </Alert>
            ))
          )}

          {powerDateAfterFiling ? (
            <Alert variant="destructive" role="alert">
              <ShieldAlert aria-hidden />
              <AlertTitle>Coherencia de fechas</AlertTitle>
              <AlertDescription className="break-words">
                La fecha del poder es posterior a la fecha de presentación de la
                solicitud ({formatDate(exam.filedAt)}): verifique el expediente.
              </AlertDescription>
            </Alert>
          ) : null}
        </SectionCard>
      </div>
    </div>
  );
}

function MissingPowerDocument({ exam, examId }: { exam: ExamDetail; examId: string }) {
  const rep = exam.representative;
  const upload = useUploadPowerDocument(examId);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [clientError, setClientError] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setClientError(null);
    const file = e.target.files?.[0] ?? null;
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const err = validateClientSide(file);
    if (err) {
      setClientError(err);
      setSelectedFile(null);
      if (inputRef.current) inputRef.current.value = '';
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = () => {
    if (!selectedFile) return;
    upload.mutate(
      { file: selectedFile, note: note.trim() || undefined },
      {
        onSuccess: () => {
          setSelectedFile(null);
          setNote('');
          if (inputRef.current) inputRef.current.value = '';
        },
      },
    );
  };

  const handleCancel = () => {
    setSelectedFile(null);
    setClientError(null);
    setNote('');
    if (inputRef.current) inputRef.current.value = '';
    upload.reset();
  };

  const uploadErrorKind = upload.isError ? classifyPowerError(upload.error) : null;
  const uploadIsExamNotFound = uploadErrorKind === 'exam-not-found';

  return (
    <div className="space-y-6">
      <SectionCard
        title="Sin Poder aportado"
        description="Aún no hay un documento digitalizado del poder notarial en este expediente. Puede subirlo ahora o dejarlo pendiente."
        contentClassName="space-y-4"
      >
        {uploadIsExamNotFound ? (
          <EmptyState
            title="Expediente no disponible"
            description="No se puede subir el PDF porque el expediente no existe o no está asignado a su usuario. Verifique con un supervisor que el expediente esté en el sistema y asignado correctamente."
            icon={<ShieldAlert className="size-6 text-destructive" />}
          />
        ) : (
          <>
            {!selectedFile ? (
              <div className="flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed p-8 text-center">
                <div className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground" aria-hidden>
                  <Upload className="size-6" />
                </div>
                <div className="space-y-1">
                  <p className="font-medium">Seleccione el archivo del poder</p>
                  <p className="text-sm text-muted-foreground">
                    PDF, PNG o JPG · máx. {MAX_SIZE_MB} MB
                  </p>
                </div>
                <input
                  ref={inputRef}
                  id="power-upload"
                  type="file"
                  accept={ALLOWED_ACCEPT}
                  onChange={handleFileChange}
                  className="sr-only"
                />
                <Button asChild>
                  <label htmlFor="power-upload" className="cursor-pointer">
                    <Upload aria-hidden /> Elegir archivo
                  </label>
                </Button>
                {clientError ? (
                  <Alert variant="destructive" role="alert" className="w-full max-w-md text-left">
                    <AlertTriangle aria-hidden />
                    <AlertDescription>{clientError}</AlertDescription>
                  </Alert>
                ) : null}
              </div>
            ) : (
              <div className="space-y-3 rounded-lg border p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="break-words text-sm font-medium">{selectedFile.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {(selectedFile.size / 1024).toFixed(1)} KB · {selectedFile.type || 'tipo desconocido'}
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={handleCancel}
                    disabled={upload.isPending}
                  >
                    Quitar
                  </Button>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="power-note" className="text-xs text-muted-foreground">
                    Nota (opcional)
                  </Label>
                  <Input
                    id="power-note"
                    type="text"
                    maxLength={255}
                    placeholder="Ej. Poder con anexos, folios 1-3"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    disabled={upload.isPending}
                  />
                </div>

                {upload.isError ? (
                  <Alert variant="destructive" role="alert">
                    <AlertTriangle aria-hidden />
                    <AlertDescription>
                      {upload.error instanceof ApiError
                        ? upload.error.message
                        : 'No se pudo subir el archivo.'}
                    </AlertDescription>
                  </Alert>
                ) : null}

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleCancel}
                    disabled={upload.isPending}
                  >
                    Cancelar
                  </Button>
                  <Button
                    type="button"
                    onClick={handleUpload}
                    disabled={upload.isPending}
                    aria-label="Subir el PDF del poder al expediente"
                  >
                    {upload.isPending ? (
                      <>
                        <Loader2 className="animate-spin" aria-hidden /> Subiendo…
                      </>
                    ) : (
                      <>
                        <Upload aria-hidden /> Subir PDF
                      </>
                    )}
                  </Button>
                </div>
              </div>
            )}

            <Alert role="status">
              <FileText aria-hidden />
              <AlertTitle>Tras la subida, ejecute el análisis IA</AlertTitle>
              <AlertDescription>
                El OCR del poder se ejecuta como parte del análisis de IA. Una vez
                subido el PDF, use el botón «Ejecutar análisis IA» del encabezado
                del expediente para procesarlo y validar sus datos.
              </AlertDescription>
            </Alert>
          </>
        )}
      </SectionCard>

      {rep ? (
        <SectionCard
          title="Metadata del poder en el expediente"
          description="Datos declarados en la solicitud (no extraídos del PDF)"
        >
          <dl>
            <InfoRow label="Apoderado">
              <span className="break-words">{rep.name || '—'}</span>
            </InfoRow>
            <InfoRow label="Firma o bufete">
              <span className="break-words">{rep.firm || '—'}</span>
            </InfoRow>
            <InfoRow label="No. de poder">
              <span className="break-all font-mono">
                {rep.powerNumber || '—'}
              </span>
            </InfoRow>
            <InfoRow label="Fecha del poder">
              {rep.powerDate ? formatDate(rep.powerDate) : '—'}
            </InfoRow>
            <InfoRow label="Documento de identidad">
              <ToneBadge tone="neutral">
                {rep.documentId ? 'Registrado (cifrado)' : 'No registrado'}
              </ToneBadge>
            </InfoRow>
          </dl>
        </SectionCard>
      ) : (
        <SectionCard title="Metadata del poder en el expediente">
          <p className="text-sm text-muted-foreground">
            La solicitud no declara representante. Sin PDF ni metadata del
            poder, no hay documentación que validar.
          </p>
        </SectionCard>
      )}
    </div>
  );
}