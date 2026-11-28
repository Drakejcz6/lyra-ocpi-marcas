'use client';

/**
 * Página de Versiones del modelo (solo Administrador): historial de modelos
 * entrenados con activación/rollback protegido por confirmación.
 *
 * Orden de lectura (hallazgo P2.7): el backend devuelve las versiones ya
 * ordenadas ACTIVE -> SHADOW -> ARCHIVED (por fecha desc dentro de cada
 * grupo, selector `list_versions`); el cliente lo respeta tal cual para que
 * el operador vea primero la versión en producción y sus candidatas SHADOW.
 */
import { useMemo, useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { Cpu } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { DataTable } from '@/shared/ui/data-table';
import { MODEL_VERSION_LABELS, PageHeader, ToneBadge } from '@/shared/ui/bits';
import { formatDate } from '@/shared/lib/format';
import { normalizeError } from '@/shared/api/api-error';
import { useModelVersions, useRollbackVersion } from '@/features/admin/hooks';
import type { ModelVersion, ModelVersionStatus } from '@/shared/types';

type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

const STATUS_TONES: Record<ModelVersionStatus, BadgeTone> = {
  ACTIVE: 'success',
  SHADOW: 'warning',
  ARCHIVED: 'neutral',
};

const percentBadge = (value: number) => `${Math.round(value * 100)}%`;

/** Página de gestión de versiones del modelo con rollback. */
export function ModelVersionsPage() {
  const { data, isLoading, isError, error, refetch } = useModelVersions();
  const rollback = useRollbackVersion();
  const [rollbackTarget, setRollbackTarget] = useState<ModelVersion | null>(null);

  const columns = useMemo<ColumnDef<ModelVersion, unknown>[]>(
    () => [
      {
        accessorKey: 'version',
        header: 'Versión',
        cell: ({ row }) => <span className="font-mono font-medium">{row.original.version}</span>,
      },
      {
        accessorKey: 'trainedAt',
        header: 'Entrenada',
        cell: ({ row }) => <span className="whitespace-nowrap">{formatDate(row.original.trainedAt)}</span>,
      },
      { accessorKey: 'trainedBy', header: 'Entrenada por' },
      {
        id: 'precision',
        accessorFn: (row) => row.metrics.precision,
        header: 'Precisión',
        cell: ({ getValue }) => (
          <ToneBadge tone="info" className="tabular-nums">{percentBadge(Number(getValue()))}</ToneBadge>
        ),
      },
      {
        id: 'recall',
        accessorFn: (row) => row.metrics.recall,
        header: 'Recall',
        cell: ({ getValue }) => (
          <ToneBadge tone="info" className="tabular-nums">{percentBadge(Number(getValue()))}</ToneBadge>
        ),
      },
      {
        id: 'f1',
        accessorFn: (row) => row.metrics.f1,
        header: 'F1',
        cell: ({ getValue }) => (
          <ToneBadge tone="info" className="tabular-nums">{percentBadge(Number(getValue()))}</ToneBadge>
        ),
      },
      {
        accessorKey: 'status',
        header: 'Estado',
        cell: ({ row }) => (
          <ToneBadge tone={STATUS_TONES[row.original.status]}>{MODEL_VERSION_LABELS[row.original.status]}</ToneBadge>
        ),
      },
      {
        accessorKey: 'notes',
        header: 'Notas',
        cell: ({ row }) => (
          <span className="block max-w-xs truncate text-sm text-muted-foreground" title={row.original.notes}>
            {row.original.notes}
          </span>
        ),
      },
      {
        id: 'actions',
        header: 'Acciones',
        cell: ({ row }) => {
          const version = row.original;
          if (version.status === 'ACTIVE') {
            return <span className="text-xs text-muted-foreground">En producción</span>;
          }
          return (
            <Button
              size="sm"
              variant="outline"
              aria-label={`Activar la versión ${version.version}`}
              onClick={() => setRollbackTarget(version)}
            >
              Activar
            </Button>
          );
        },
      },
    ],
    [],
  );

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Versiones del modelo"
        description="Historial de modelos entrenados y control de activación/rollback"
        icon={<Cpu className="size-5" aria-hidden />}
      />

      <DataTable
        columns={columns}
        data={data ?? []}
        isLoading={isLoading}
        error={isError ? normalizeError(error).message : null}
        onRetry={() => void refetch()}
        emptyTitle="Sin versiones del modelo"
        emptyDescription="Aún no se ha entrenado ninguna versión del modelo de IA."
        hidePagination={(data?.length ?? 0) <= 10}
      />

      <p role="note" className="text-xs text-muted-foreground">
        El rollback requiere confirmación y queda registrado en auditoría. Solo Administrador.
      </p>

      <ConfirmDialog
        open={rollbackTarget !== null}
        onOpenChange={(open) => {
          if (!open) setRollbackTarget(null);
        }}
        title={`¿Activar la versión ${rollbackTarget?.version ?? ''}?`}
        description="Se revertirá (rollback) a esta versión y la actual quedará archivada. Los análisis posteriores usarán este modelo."
        confirmLabel="Activar versión"
        tone="default"
        isPending={rollback.isPending}
        onConfirm={() => {
          if (!rollbackTarget) return;
          rollback.mutate(rollbackTarget.id, {
            onSettled: () => setRollbackTarget(null),
          });
        }}
      />
    </div>
  );
}
