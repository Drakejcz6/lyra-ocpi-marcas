'use client';

/**
 * DataTable genérica sobre TanStack Table.
 * Soporta paginación/sorting controlados (server-driven con Django) y modo cliente.
 * Encapsula estados de carga, error y vacío.
 */
import type { ReactNode } from 'react';
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
  type PaginationState,
  type SortingState,
} from '@tanstack/react-table';
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { cn } from '@/lib/utils';
import { EmptyState, ErrorState } from '@/shared/ui/bits';

export interface DataTableProps<TData> {
  columns: ColumnDef<TData, unknown>[];
  data?: TData[];
  isLoading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  /** Contenido mostrado cuando no hay filas. */
  emptyState?: ReactNode;
  emptyTitle?: string;
  emptyDescription?: string;
  /** Paginación/sorting controlados por el servidor (contrato Paginated<T>). */
  manualPagination?: boolean;
  manualSorting?: boolean;
  pageCount?: number;
  pagination?: PaginationState;
  onPaginationChange?: (pagination: PaginationState) => void;
  sorting?: SortingState;
  onSortingChange?: (sorting: SortingState) => void;
  totalRows?: number;
  pageSize?: number;
  /** Fila clicable (ej: abrir examen). */
  onRowClick?: (row: TData) => void;
  className?: string;
  /** Oculta controles de paginación. */
  hidePagination?: boolean;
}

export function DataTable<TData>({
  columns,
  data,
  isLoading,
  error,
  onRetry,
  emptyState,
  emptyTitle = 'Sin resultados',
  emptyDescription,
  manualPagination = false,
  manualSorting = false,
  pageCount = 1,
  pagination,
  onPaginationChange,
  sorting,
  onSortingChange,
  totalRows,
  pageSize = 10,
  onRowClick,
  className,
  hidePagination = false,
}: DataTableProps<TData>) {
  const table = useReactTable({
    data: data ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination,
    manualSorting,
    pageCount: manualPagination ? pageCount : undefined,
    state: {
      pagination,
      sorting,
    },
    onPaginationChange: manualPagination && onPaginationChange ? (updater) => {
      if (typeof updater === 'function') {
        onPaginationChange(updater(pagination ?? { pageIndex: 0, pageSize }));
      } else {
        onPaginationChange(updater);
      }
    } : undefined,
    onSortingChange: manualSorting && onSortingChange ? (updater) => {
      if (typeof updater === 'function') {
        onSortingChange(updater(sorting ?? []));
      } else {
        onSortingChange(updater);
      }
    } : undefined,
  });

  if (error && !isLoading) {
    return <ErrorState message={error} onRetry={onRetry} className={className} />;
  }

  const rows = table.getRowModel().rows;

  if (!isLoading && rows.length === 0) {
    return emptyState ?? <EmptyState title={emptyTitle} description={emptyDescription} className={className} />;
  }

  const currentPageSize = pagination?.pageSize ?? pageSize;
  const currentPageIndex = pagination?.pageIndex ?? 0;
  const total = totalRows ?? rows.length;
  const pageStart = total === 0 ? 0 : currentPageIndex * currentPageSize + 1;
  const pageEnd = Math.min((currentPageIndex + 1) * currentPageSize, total);

  return (
    <div className={cn('flex flex-col gap-3', className)}>
      <div className="overflow-hidden rounded-lg border">
        <div className="overflow-x-auto scrollbar-slim">
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((headerGroup) => (
                <TableRow key={headerGroup.id} className="bg-muted/60 hover:bg-muted/60">
                  {headerGroup.headers.map((header) => (
                    <TableHead key={header.id} className="whitespace-nowrap font-semibold">
                      {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                    </TableHead>
                  ))}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {isLoading
                ? Array.from({ length: Math.min(currentPageSize, 8) }).map((_, i) => (
                    <TableRow key={`skeleton-${i}`}>
                      {columns.map((_, j) => (
                        <TableCell key={`skeleton-cell-${j}`}>
                          <Skeleton className="h-4 w-full max-w-[180px]" />
                        </TableCell>
                      ))}
                    </TableRow>
                  ))
                : rows.map((row) => (
                    <TableRow
                      key={row.id}
                      className={cn(onRowClick && 'cursor-pointer')}
                      onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                      tabIndex={onRowClick ? 0 : undefined}
                      onKeyDown={
                        onRowClick
                          ? (event) => {
                              if (event.key === 'Enter' || event.key === ' ') {
                                event.preventDefault();
                                onRowClick(row.original);
                              }
                            }
                          : undefined
                      }
                      aria-label={onRowClick ? 'Abrir detalle' : undefined}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <TableCell key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</TableCell>
                      ))}
                    </TableRow>
                  ))}
            </TableBody>
          </Table>
        </div>
      </div>

      {!hidePagination ? (
        <div className="flex flex-col items-center justify-between gap-3 sm:flex-row">
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {isLoading ? 'Cargando…' : `${pageStart}-${pageEnd} de ${total} resultado(s)`}
          </p>
          <div className="flex items-center gap-1.5">
            <Button variant="outline" size="icon" className="size-8" aria-label="Primera página" disabled={currentPageIndex === 0 || isLoading} onClick={() => onPaginationChange?.({ pageIndex: 0, pageSize: currentPageSize })}>
              <ChevronsLeft aria-hidden />
            </Button>
            <Button variant="outline" size="icon" className="size-8" aria-label="Página anterior" disabled={currentPageIndex === 0 || isLoading} onClick={() => onPaginationChange?.({ pageIndex: Math.max(0, currentPageIndex - 1), pageSize: currentPageSize })}>
              <ChevronLeft aria-hidden />
            </Button>
            <span className="min-w-16 text-center text-sm tabular-nums">
              Página {currentPageIndex + 1}{manualPagination ? ` de ${Math.max(1, pageCount)}` : ''}
            </span>
            <Button variant="outline" size="icon" className="size-8" aria-label="Página siguiente" disabled={manualPagination ? currentPageIndex >= pageCount - 1 : rows.length < currentPageSize || isLoading} onClick={() => onPaginationChange?.({ pageIndex: currentPageIndex + 1, pageSize: currentPageSize })}>
              <ChevronRight aria-hidden />
            </Button>
            <Button variant="outline" size="icon" className="size-8" aria-label="Última página" disabled={manualPagination ? currentPageIndex >= pageCount - 1 : rows.length < currentPageSize || isLoading} onClick={() => onPaginationChange?.({ pageIndex: Math.max(0, pageCount - 1), pageSize: currentPageSize })}>
              <ChevronsRight aria-hidden />
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
