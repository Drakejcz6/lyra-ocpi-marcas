'use client';

/**
 * Página de Procesamiento por Lotes (OCPI).
 * Permite seleccionar hasta 10 documentos (PDF/imágenes), encolarlos de forma
 * asíncrona, seguir el progreso por documento y consultar el historial de lotes.
 */
import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { FileClock, FileText, Play, UploadCloud, X } from 'lucide-react';
import { toast } from 'sonner';
import { navigate } from '@/app/router/router';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import { Skeleton } from '@/components/ui/skeleton';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { useBatchStatus, useBatches, useBatchUpload } from '@/features/batch/hooks';
import { MAX_BATCH_FILES, validateFiles } from '@/features/batch/schemas';
import { queryKeys } from '@/shared/api/query-keys';
import { formatDateTime } from '@/shared/lib/format';
import type { BatchItemState, BatchState } from '@/shared/types';
import { EmptyState, ErrorState, PageHeader, ScoreBadge, SectionCard, ToneBadge } from '@/shared/ui/bits';
import { cn } from '@/lib/utils';

type StateTone = 'neutral' | 'warning' | 'success' | 'danger';

const BATCH_STATE_TONE: Record<BatchState, StateTone> = {
  PENDING: 'neutral',
  PROCESSING: 'warning',
  COMPLETED: 'success',
  FAILED: 'danger',
};

const BATCH_STATE_LABEL: Record<BatchState, string> = {
  PENDING: 'En cola',
  PROCESSING: 'Procesando',
  COMPLETED: 'Completado',
  FAILED: 'Fallido',
};

const ITEM_STATE_TONE: Record<BatchItemState, StateTone> = {
  QUEUED: 'neutral',
  PROCESSING: 'warning',
  DONE: 'success',
  FAILED: 'danger',
};

const ITEM_STATE_LABEL: Record<BatchItemState, string> = {
  QUEUED: 'En cola',
  PROCESSING: 'Procesando',
  DONE: 'Completado',
  FAILED: 'Error',
};

/** Tamaño humanizado en B/KB/MB/GB con 1 decimal cuando aplica. */
function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  const mb = kb / 1024;
  if (mb < 1024) return `${mb.toFixed(1)} MB`;
  return `${(mb / 1024).toFixed(1)} GB`;
}

export function BatchPage() {
  const [files, setFiles] = useState<File[]>([]);
  const [batchId, setBatchId] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const notifiedBatchRef = useRef<string | null>(null);
  const queryClient = useQueryClient();

  const upload = useBatchUpload();
  const {
    data: status,
    isLoading: statusIsLoading,
    isError: statusIsError,
    refetch: refetchStatus,
  } = useBatchStatus(batchId);
  const batches = useBatches();
  const batchList = batches.data ?? [];

  /* Notifica una sola vez cuando el lote activo termina y refresca el historial. */
  useEffect(() => {
    if (!status) return;
    if (status.status !== 'COMPLETED' && status.status !== 'FAILED') return;
    if (notifiedBatchRef.current === status.id) return;
    notifiedBatchRef.current = status.id;
    if (status.status === 'COMPLETED') {
      toast.success(`Lote completado: ${status.processed - status.failed} exitoso(s), ${status.failed} con error.`);
    } else {
      toast.error('El lote falló. Revise los errores por documento.');
    }
    void queryClient.invalidateQueries({ queryKey: queryKeys.batch.list });
  }, [status, queryClient]);

  /** Fusiona los archivos entrantes con los ya seleccionados y valida el lote. */
  function addFiles(incoming: File[]) {
    if (incoming.length === 0) return;
    const merged = [...files];
    for (const file of incoming) {
      const duplicate = merged.some((f) => f.name === file.name && f.size === file.size);
      if (!duplicate) merged.push(file);
    }
    const validation = validateFiles(merged);
    if (!validation.ok) {
      toast.error(validation.message);
      return;
    }
    setFiles(validation.files);
  }

  function handleInputFiles(event: ChangeEvent<HTMLInputElement>) {
    addFiles(Array.from(event.target.files ?? []));
    event.target.value = '';
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setIsDragging(false);
    addFiles(Array.from(event.dataTransfer.files ?? []));
  }

  function removeFile(target: File) {
    setFiles((prev) => prev.filter((f) => !(f.name === target.name && f.size === target.size)));
  }

  function handleProcess() {
    const validation = validateFiles(files);
    if (!validation.ok) {
      toast.error(validation.message);
      return;
    }
    upload.mutate(validation.files.map((f) => f.name), {
      onSuccess: (data) => {
        setBatchId(data.batchId);
        setFiles([]);
      },
    });
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Lotes de documentos"
        description="Procese hasta 10 solicitudes en PDF/imágenes de forma asíncrona"
        icon={<FileClock className="size-5" aria-hidden />}
      />

      <SectionCard
        title="1. Selección de documentos"
        description={`Adjunte las solicitudes de examen; máximo ${MAX_BATCH_FILES} por lote.`}
      >
        <div className="space-y-4">
          <label
            htmlFor="batch-files"
            className="block cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring"
            onDragOver={(event) => {
              event.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
          >
            <div
              className={cn(
                'cursor-pointer rounded-lg border-2 border-dashed border-teal-700/40 bg-teal-50/40 p-8 text-center transition-colors hover:bg-teal-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring dark:bg-teal-950/20 dark:hover:bg-teal-900/30',
                'has-[input:focus-visible]:outline has-[input:focus-visible]:outline-2 has-[input:focus-visible]:outline-ring',
                isDragging && 'border-teal-700 bg-teal-50 dark:bg-teal-900/40',
              )}
            >
              <UploadCloud className="mx-auto size-8 text-teal-700 dark:text-teal-400" aria-hidden />
              <p className="mt-2 font-medium">Arrastre o seleccione documentos</p>
              <p className="mt-1 text-sm text-muted-foreground">PDF, PNG, JPG o WEBP · máx. 10 archivos</p>
              <input
                type="file"
                id="batch-files"
                multiple
                accept=".pdf,.png,.jpg,.jpeg,.webp"
                className="sr-only"
                onChange={handleInputFiles}
                aria-label="Seleccionar documentos para el lote"
              />
            </div>
          </label>

          {files.length > 0 ? (
            <ul className="space-y-2" aria-label="Documentos seleccionados">
              {files.map((file) => (
                <li
                  key={`${file.name}-${file.size}-${file.lastModified}`}
                  className="flex items-center gap-3 rounded-md border p-2.5"
                >
                  <FileText className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                  <span className="min-w-0 flex-1 truncate text-sm" title={file.name}>
                    {file.name}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{formatFileSize(file.size)}</span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    onClick={() => removeFile(file)}
                    aria-label={`Quitar ${file.name}`}
                  >
                    <X aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-muted-foreground">
              {files.length} de {MAX_BATCH_FILES} seleccionado(s)
            </p>
            <Button
              type="button"
              onClick={handleProcess}
              disabled={files.length === 0 || upload.isPending}
            >
              <Play aria-hidden />
              {upload.isPending ? 'Encolando…' : 'Procesar lote'}
            </Button>
          </div>
        </div>
      </SectionCard>

      {batchId ? (
        <SectionCard title="2. Progreso del lote" description="El procesamiento avanza automáticamente cada 2 segundos.">
          {statusIsLoading ? (
            <div className="space-y-4" aria-hidden>
              <Skeleton className="h-3 w-full rounded-full" />
              <div className="space-y-2">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-10 w-full" />
                ))}
              </div>
            </div>
          ) : statusIsError ? (
            <ErrorState onRetry={() => void refetchStatus()} />
          ) : status ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <ToneBadge tone={BATCH_STATE_TONE[status.status]}>{BATCH_STATE_LABEL[status.status]}</ToneBadge>
                <span className="text-sm text-muted-foreground">
                  {status.processed} de {status.total} procesado(s)
                </span>
                {status.failed > 0 ? <ToneBadge tone="danger">{status.failed} con error</ToneBadge> : null}
              </div>

              <Progress
                value={status.total ? Math.round((status.processed / status.total) * 100) : 0}
                aria-label="Progreso del lote"
              />

              {status.items.length > 0 ? (
                <div className="rounded-lg border [&_[data-slot=table-container]]:scrollbar-slim">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Documento</TableHead>
                        <TableHead>Estado</TableHead>
                        <TableHead>Confianza IA</TableHead>
                        <TableHead>Expediente generado</TableHead>
                        <TableHead>Error</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {status.items.map((item) => {
                        const examId = item.examId;
                        return (
                          <TableRow key={item.id}>
                            <TableCell className="max-w-xs">
                              <span className="block truncate" title={item.fileName}>
                                {item.fileName}
                              </span>
                            </TableCell>
                            <TableCell>
                              <ToneBadge tone={ITEM_STATE_TONE[item.status]}>
                                {item.status === 'PROCESSING' ? (
                                  <span className="mr-1 inline-block size-1.5 animate-pulse rounded-full bg-current" aria-hidden />
                                ) : null}
                                {ITEM_STATE_LABEL[item.status]}
                              </ToneBadge>
                            </TableCell>
                            <TableCell>
                              <ScoreBadge score={item.confidence} />
                            </TableCell>
                            <TableCell>
                              {examId ? (
                                <button
                                  type="button"
                                  onClick={() => navigate(`/exams/${examId}`)}
                                  className="rounded font-mono text-xs text-teal-700 underline underline-offset-2 hover:text-teal-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring dark:text-teal-400 dark:hover:text-teal-300"
                                >
                                  {examId}
                                </button>
                              ) : (
                                <span className="text-muted-foreground">—</span>
                              )}
                            </TableCell>
                            <TableCell className="max-w-xs">
                              {item.error ? (
                                <span className="block max-w-xs whitespace-normal break-words text-xs text-red-700 dark:text-red-400">
                                  {item.error}
                                </span>
                              ) : (
                                <span className="text-muted-foreground">—</span>
                              )}
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">Sin documentos en este lote.</p>
              )}
            </div>
          ) : null}
        </SectionCard>
      ) : null}

      <SectionCard title="3. Historial de lotes" description="Lotes encolados anteriormente en esta sesión.">
        {batches.isLoading ? (
          <div className="space-y-2" aria-hidden>
            {Array.from({ length: 3 }).map((_, i) => (
              <Skeleton key={i} className="h-16 w-full" />
            ))}
          </div>
        ) : batches.isError ? (
          <ErrorState onRetry={() => void batches.refetch()} />
        ) : batchList.length === 0 ? (
          <EmptyState
            title="Sin lotes procesados aún"
            description="Cuando procese su primer lote aparecerá en este historial."
            icon={<FileClock className="size-6" aria-hidden />}
          />
        ) : (
          <div className="max-h-64 space-y-2 overflow-y-auto scrollbar-slim">
            {batchList.map((batch) => (
              <div key={batch.id} className="flex flex-wrap items-center gap-3 rounded-lg border p-3">
                <span className="font-mono text-xs" title={batch.id}>
                  {batch.id}
                </span>
                <ToneBadge tone={BATCH_STATE_TONE[batch.status]}>{BATCH_STATE_LABEL[batch.status]}</ToneBadge>
                <span className="text-xs text-muted-foreground">{formatDateTime(batch.createdAt)}</span>
                <span className="text-xs text-muted-foreground">
                  {batch.processed}/{batch.total} · {batch.failed} error(es)
                </span>
                <Button type="button" variant="outline" size="sm" className="ml-auto" onClick={() => setBatchId(batch.id)}>
                  Ver progreso
                </Button>
              </div>
            ))}
          </div>
        )}
      </SectionCard>

      <p role="note" className="text-xs text-muted-foreground">
        Los documentos ilegibles se marcan como error y no generan expediente. En producción, el backend ingesta los PDF reales.
      </p>
    </div>
  );
}
