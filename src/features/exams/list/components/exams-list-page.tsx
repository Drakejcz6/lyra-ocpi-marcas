'use client';

/**
 * Página de la cola de exámenes (lista de solicitudes de registro de marca).
 * Filtros con búsqueda debounced (estado, clase Niza, confianza IA, fecha desde)
 * y tabla con paginación y ordenamiento controlados por el servidor vía useExams.
 */
import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ChevronsUpDown, FileStack, RotateCcw, Search } from 'lucide-react';
import type { Column, ColumnDef, PaginationState, SortingState } from '@tanstack/react-table';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { navigate } from '@/app/router/router';
import { useExams } from '@/features/exams/hooks';
import { useDebounce } from '@/shared/hooks/use-debounce';
import { formatDate } from '@/shared/lib/format';
import {
  EXAM_STATUS_LABELS,
  PageHeader,
  ScoreBadge,
  SectionCard,
  SIGN_TYPE_LABELS,
  StatusBadge,
  ToneBadge,
} from '@/shared/ui/bits';
import { DataTable } from '@/shared/ui/data-table';
import type { ConfidenceBucket, ExamListParams, ExamStatus, ExamSummary } from '@/shared/types';

/* ------------------------------- constantes ------------------------------- */

const PAGE_SIZE = 10;
const ALL_STATUS = 'ALL';
const ALL_CLASS = 'ALL';

/** Campos permitidos para ordenar en el servidor (contrato `ordering`). */
const SORTABLE_FIELDS: ReadonlySet<string> = new Set([
  'fileNumber',
  'trademarkName',
  'nizaClass',
  'aiConfidence',
  'filedAt',
]);

const STATUS_OPTIONS: ExamStatus[] = [
  'PENDING',
  'QUEUED',
  'IN_ANALYSIS',
  'AI_COMPLETED',
  'IN_REVIEW',
  'APPROVED',
  'REJECTED',
  'OBSERVED',
];

const NIZA_CLASSES: number[] = Array.from({ length: 45 }, (_, index) => index + 1);

const CONFIDENCE_OPTIONS: { value: ConfidenceBucket; label: string }[] = [
  { value: 'all', label: 'Todas' },
  { value: 'high', label: 'Alta (>90%)' },
  { value: 'medium', label: 'Media (70-90%)' },
  { value: 'low', label: 'Baja (<70%)' },
];

/** Mapea SortingState (una columna) al parámetro `ordering` del backend. */
function mapSortingToOrdering(sorting: SortingState): string {
  const first = sorting[0];
  if (!first || !SORTABLE_FIELDS.has(first.id)) return '-filedAt';
  return first.desc ? `-${first.id}` : first.id;
}

/* ---------------------------- encabezado ordenable ---------------------------- */

/** Encabezado ordenable accesible: botón con aria-label e indicador de dirección. */
function SortableHeader({ column, label }: { column: Column<ExamSummary, unknown>; label: string }) {
  const direction = column.getIsSorted();
  return (
    <button
      type="button"
      onClick={column.getToggleSortingHandler()}
      className="inline-flex items-center gap-1 rounded outline-none focus-visible:ring-2 focus-visible:ring-ring"
      aria-label={`Ordenar por ${label}`}
    >
      {label}
      {direction === 'asc' ? (
        <ArrowUp className="size-3.5" aria-hidden />
      ) : direction === 'desc' ? (
        <ArrowDown className="size-3.5" aria-hidden />
      ) : (
        <ChevronsUpDown className="size-3.5 opacity-50" aria-hidden />
      )}
    </button>
  );
}

/* --------------------------------- página --------------------------------- */

/** Cola de exámenes: filtros combinables + tabla server-driven. */
export function ExamsListPage() {
  const [searchInput, setSearchInput] = useState('');
  const [statusFilter, setStatusFilter] = useState<ExamStatus | typeof ALL_STATUS>(ALL_STATUS);
  const [classFilter, setClassFilter] = useState<string>(ALL_CLASS);
  const [confidenceFilter, setConfidenceFilter] = useState<ConfidenceBucket>('all');
  const [dateFrom, setDateFrom] = useState('');
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: PAGE_SIZE });
  const [sorting, setSorting] = useState<SortingState>([{ id: 'filedAt', desc: true }]);

  const debouncedSearch = useDebounce(searchInput, 400);

  /** Al cambiar cualquier filtro se vuelve a la primera página. */
  function resetToFirstPage() {
    setPagination((prev) => (prev.pageIndex === 0 ? prev : { ...prev, pageIndex: 0 }));
  }

  /** Params del backend: se omiten los filtros vacíos o "todos". */
  const listParams = useMemo<ExamListParams>(() => {
    const params: ExamListParams = {
      page: pagination.pageIndex + 1,
      pageSize: pagination.pageSize,
      ordering: mapSortingToOrdering(sorting),
    };
    const search = debouncedSearch.trim();
    if (search) params.search = search;
    if (statusFilter !== ALL_STATUS) params.status = statusFilter;
    if (classFilter !== ALL_CLASS) params.nizaClass = Number(classFilter);
    if (confidenceFilter !== 'all') params.confidence = confidenceFilter;
    if (dateFrom) params.dateFrom = dateFrom;
    return params;
  }, [pagination, sorting, debouncedSearch, statusFilter, classFilter, confidenceFilter, dateFrom]);

  const examsQuery = useExams(listParams);
  const pageCount = Math.ceil((examsQuery.data?.count ?? 0) / PAGE_SIZE);

  const columns = useMemo<ColumnDef<ExamSummary, unknown>[]>(
    () => [
      {
        id: 'fileNumber',
        // accessorFn requerido: TanStack solo ordena columnas con accessor (getCanSort).
        accessorFn: (row) => row.fileNumber,
        header: ({ column }) => <SortableHeader column={column} label="Expediente" />,
        cell: ({ row }) => (
          <span className="font-mono text-sm font-medium tabular-nums">{row.original.fileNumber}</span>
        ),
      },
      {
        id: 'trademarkName',
        accessorFn: (row) => row.trademarkName,
        header: ({ column }) => <SortableHeader column={column} label="Marca solicitada" />,
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="max-w-[200px] truncate font-medium" title={row.original.trademarkName}>
              {row.original.trademarkName}
            </span>
            <span className="text-xs text-muted-foreground">
              {SIGN_TYPE_LABELS[row.original.signType] ?? row.original.signType}
            </span>
          </div>
        ),
      },
      {
        id: 'applicantName',
        header: 'Titular / Solicitante',
        cell: ({ row }) => (
          <span className="block max-w-[220px] truncate" title={row.original.applicantName}>
            {row.original.applicantName}
          </span>
        ),
      },
      {
        id: 'nizaClass',
        accessorFn: (row) => row.nizaClass,
        header: ({ column }) => <SortableHeader column={column} label="Clase" />,
        cell: ({ row }) => <ToneBadge tone="info">Clase {row.original.nizaClass}</ToneBadge>,
      },
      {
        id: 'status',
        header: 'Estado',
        cell: ({ row }) => <StatusBadge status={row.original.status} />,
      },
      {
        id: 'aiConfidence',
        accessorFn: (row) => row.aiConfidence,
        header: ({ column }) => <SortableHeader column={column} label="Confianza IA" />,
        cell: ({ row }) => <ScoreBadge score={row.original.aiConfidence} />,
      },
      {
        id: 'filedAt',
        accessorFn: (row) => row.filedAt,
        header: ({ column }) => <SortableHeader column={column} label="Presentada" />,
        cell: ({ row }) => <span className="tabular-nums">{formatDate(row.original.filedAt)}</span>,
      },
      {
        id: 'assignedTo',
        header: 'Asignado a',
        cell: ({ row }) => (
          <span className="block max-w-[160px] truncate" title={row.original.assignedTo ?? undefined}>
            {row.original.assignedTo ?? '—'}
          </span>
        ),
      },
    ],
    [],
  );

  /** Restablece todos los filtros y el estado de la tabla. */
  function handleClearFilters() {
    setSearchInput('');
    setStatusFilter(ALL_STATUS);
    setClassFilter(ALL_CLASS);
    setConfidenceFilter('all');
    setDateFrom('');
    setPagination({ pageIndex: 0, pageSize: PAGE_SIZE });
    setSorting([{ id: 'filedAt', desc: true }]);
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Cola de exámenes"
        description="Solicitudes de registro de marca en proceso de examen sustantivo"
        icon={<FileStack className="size-5" aria-hidden />}
      />

      <SectionCard title="Filtros" contentClassName="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="exam-search" className="text-xs font-medium text-muted-foreground">
            Búsqueda
          </label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              id="exam-search"
              type="search"
              className="pl-8"
              placeholder="Expediente, marca o titular"
              aria-label="Buscar por expediente, marca o titular"
              value={searchInput}
              onChange={(event) => {
                setSearchInput(event.target.value);
                resetToFirstPage();
              }}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span id="exam-status-label" className="text-xs font-medium text-muted-foreground">
            Estado
          </span>
          <Select
            value={statusFilter}
            onValueChange={(value) => {
              setStatusFilter(value as ExamStatus | typeof ALL_STATUS);
              resetToFirstPage();
            }}
          >
            <SelectTrigger className="w-full" aria-labelledby="exam-status-label" aria-label="Filtrar por estado">
              <SelectValue placeholder="Todos" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL_STATUS}>Todos</SelectItem>
              {STATUS_OPTIONS.map((status) => (
                <SelectItem key={status} value={status}>
                  {EXAM_STATUS_LABELS[status]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <span id="exam-class-label" className="text-xs font-medium text-muted-foreground">
            Clase Niza
          </span>
          <Select
            value={classFilter}
            onValueChange={(value) => {
              setClassFilter(value);
              resetToFirstPage();
            }}
          >
            <SelectTrigger className="w-full" aria-labelledby="exam-class-label" aria-label="Filtrar por clase Niza">
              <SelectValue placeholder="Todas las clases" />
            </SelectTrigger>
            <SelectContent className="max-h-72 overflow-y-auto scrollbar-slim">
              <SelectItem value={ALL_CLASS}>Todas las clases</SelectItem>
              {NIZA_CLASSES.map((nizaClass) => (
                <SelectItem key={nizaClass} value={String(nizaClass)}>
                  Clase {nizaClass}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <span id="exam-confidence-label" className="text-xs font-medium text-muted-foreground">
            Confianza IA
          </span>
          <Select
            value={confidenceFilter}
            onValueChange={(value) => {
              setConfidenceFilter(value as ConfidenceBucket);
              resetToFirstPage();
            }}
          >
            <SelectTrigger
              className="w-full"
              aria-labelledby="exam-confidence-label"
              aria-label="Filtrar por confianza de la IA"
            >
              <SelectValue placeholder="Todas" />
            </SelectTrigger>
            <SelectContent>
              {CONFIDENCE_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="exam-date-from" className="text-xs font-medium text-muted-foreground">
            Desde
          </label>
          <Input
            id="exam-date-from"
            type="date"
            aria-label="Presentadas desde"
            value={dateFrom}
            onChange={(event) => {
              setDateFrom(event.target.value);
              resetToFirstPage();
            }}
          />
        </div>

        <div className="flex items-end">
          <Button
            type="button"
            variant="ghost"
            className="w-full sm:w-auto"
            onClick={handleClearFilters}
            aria-label="Limpiar filtros"
          >
            <RotateCcw aria-hidden />
            Limpiar filtros
          </Button>
        </div>
      </SectionCard>

      <DataTable
        columns={columns}
        data={examsQuery.data?.results}
        isLoading={examsQuery.isLoading}
        error={examsQuery.isError ? 'No se pudo cargar la cola de exámenes.' : null}
        onRetry={() => examsQuery.refetch()}
        emptyTitle="No hay exámenes que coincidan con los filtros"
        emptyDescription="Modifique la búsqueda o limpie los filtros para ver resultados."
        manualPagination
        manualSorting
        pageCount={pageCount}
        pagination={pagination}
        onPaginationChange={setPagination}
        sorting={sorting}
        onSortingChange={(nextSorting) => {
          setSorting(nextSorting);
          setPagination((prev) => ({ ...prev, pageIndex: 0 }));
        }}
        totalRows={examsQuery.data?.count ?? 0}
        pageSize={PAGE_SIZE}
        onRowClick={(row) => navigate('/exams/' + row.id)}
      />
    </div>
  );
}
