'use client';

/**
 * Página de Auditoría global del sistema (solo Administrador, solo lectura):
 * registro inmutable de acciones con filtro por tipo y paginación server-side.
 */
import { useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { ScrollText } from 'lucide-react';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { DataTable } from '@/shared/ui/data-table';
import { PageHeader, ToneBadge } from '@/shared/ui/bits';
import { formatDateTime } from '@/shared/lib/format';
import { ROLE_SHORT_LABELS } from '@/shared/lib/rbac';
import { normalizeError } from '@/shared/api/api-error';
import { AUDIT_ACTION_LABELS, useAuditLogs } from '@/features/admin/hooks';
import type { AuditAction, AuditEvent } from '@/shared/types';

type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

const PAGE_SIZE = 10;

const ACTION_TONES: Partial<Record<AuditAction, BadgeTone>> = {
  FEEDBACK_ACCEPTED: 'success',
  MODEL_ACTIVATED: 'success',
  FEEDBACK_REJECTED: 'danger',
  MODEL_ROLLBACK: 'danger',
  FEEDBACK_CORRECTED: 'warning',
};

const ACTION_FILTER_OPTIONS = Object.keys(AUDIT_ACTION_LABELS) as AuditAction[];

const columns: ColumnDef<AuditEvent, unknown>[] = [
  {
    accessorKey: 'timestamp',
    header: 'Fecha',
    cell: ({ row }) => <span className="whitespace-nowrap tabular-nums">{formatDateTime(row.original.timestamp)}</span>,
  },
  { accessorKey: 'actor', header: 'Actor' },
  {
    accessorKey: 'actorRole',
    header: 'Rol',
    cell: ({ row }) => <ToneBadge tone="neutral">{ROLE_SHORT_LABELS[row.original.actorRole]}</ToneBadge>,
  },
  {
    accessorKey: 'action',
    header: 'Acción',
    cell: ({ row }) => (
      <ToneBadge tone={ACTION_TONES[row.original.action] ?? 'info'}>
        {AUDIT_ACTION_LABELS[row.original.action]}
      </ToneBadge>
    ),
  },
  {
    accessorKey: 'target',
    header: 'Expediente / Objetivo',
    cell: ({ row }) => <span className="font-mono text-xs">{row.original.target}</span>,
  },
  {
    accessorKey: 'details',
    header: 'Detalles',
    cell: ({ row }) => (
      <span className="block max-w-sm truncate text-sm text-muted-foreground" title={row.original.details}>
        {row.original.details ?? '—'}
      </span>
    ),
  },
];

/** Página de auditoría del sistema (solo lectura). */
export function AuditLogsPage() {
  const [actionFilter, setActionFilter] = useState<AuditAction | 'all'>('all');
  const [pageIndex, setPageIndex] = useState(0);

  const { data, isLoading, isError, error, refetch } = useAuditLogs({
    page: pageIndex + 1,
    pageSize: PAGE_SIZE,
    action: actionFilter === 'all' ? undefined : actionFilter,
  });

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Auditoría del sistema"
        description="Registro inmutable de acciones (solo lectura)"
        icon={<ScrollText className="size-5" aria-hidden />}
        actions={<ToneBadge tone="neutral">Solo lectura</ToneBadge>}
      />

      <div className="flex w-full max-w-xs flex-col gap-1.5">
        <Label htmlFor="audit-action-filter">Filtrar por acción</Label>
        <Select
          value={actionFilter}
          onValueChange={(value) => {
            setActionFilter(value as AuditAction | 'all');
            setPageIndex(0);
          }}
        >
          <SelectTrigger id="audit-action-filter" aria-label="Filtrar por acción">
            <SelectValue placeholder="Todas las acciones" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Todas las acciones</SelectItem>
            {ACTION_FILTER_OPTIONS.map((action) => (
              <SelectItem key={action} value={action}>
                {AUDIT_ACTION_LABELS[action]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <DataTable<AuditEvent>
        columns={columns}
        data={data?.results}
        isLoading={isLoading}
        error={isError ? normalizeError(error).message : null}
        onRetry={() => void refetch()}
        emptyTitle="Sin eventos"
        emptyDescription="Aún no hay acciones registradas con este filtro."
        manualPagination
        pageCount={Math.max(1, Math.ceil((data?.count ?? 0) / PAGE_SIZE))}
        pagination={{ pageIndex, pageSize: PAGE_SIZE }}
        onPaginationChange={(pagination) => setPageIndex(pagination.pageIndex)}
        totalRows={data?.count ?? 0}
        pageSize={PAGE_SIZE}
      />
    </div>
  );
}
