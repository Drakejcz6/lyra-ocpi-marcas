/**
 * Tests de DataTable (TanStack Table): navegación de paginación manual,
 * estado de error con reintento y controles deshabilitados en los extremos.
 * La tabla es el componente transversal de las colas del sistema.
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { DataTable } from '@/shared/ui/data-table';
import { buildExamSummary } from '@/test/factories';
import type { ColumnDef, PaginationState } from '@tanstack/react-table';
import type { ExamSummary } from '@/shared/types';

const columns: ColumnDef<ExamSummary, unknown>[] = [
  {
    id: 'fileNumber',
    accessorFn: (row) => row.fileNumber,
    header: 'Expediente',
    cell: ({ row }) => <span>{row.original.fileNumber}</span>,
  },
  {
    id: 'status',
    accessorFn: (row) => row.status,
    header: 'Estado',
    cell: ({ row }) => <span>{row.original.status}</span>,
  },
];

const rows = [
  buildExamSummary(),
  buildExamSummary({ id: 'exam-2025-0146', fileNumber: '2025-0146' }),
  buildExamSummary({ id: 'exam-2025-0145', fileNumber: '2025-0145' }),
];

function setupManualTable(overrides: { pageIndex?: number; pageCount?: number } = {}) {
  const onPaginationChange = vi.fn();
  const pagination: PaginationState = { pageIndex: overrides.pageIndex ?? 1, pageSize: 2 };
  render(
    <DataTable
      columns={columns}
      data={rows}
      manualPagination
      pageCount={overrides.pageCount ?? 4}
      pagination={pagination}
      onPaginationChange={onPaginationChange}
      totalRows={8}
      pageSize={2}
    />,
  );
  return { onPaginationChange };
}

describe('DataTable — paginación manual server-driven', () => {
  it('renderiza filas y el indicador del rango de la página', () => {
    render(
      <DataTable columns={columns} data={rows} pagination={{ pageIndex: 0, pageSize: 2 }} totalRows={8} pageSize={2} />,
    );
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getAllByText('2025-0147').length).toBeGreaterThan(0);
    expect(screen.getByText('1-2 de 8 resultado(s)')).toBeInTheDocument();
  });

  it('habilita primera/anterior/siguiente/última en una página intermedia', async () => {
    const { onPaginationChange } = setupManualTable({ pageIndex: 1, pageCount: 4 });

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Primera página' }));
    expect(onPaginationChange).toHaveBeenLastCalledWith({ pageIndex: 0, pageSize: 2 });

    await user.click(screen.getByRole('button', { name: 'Última página' }));
    expect(onPaginationChange).toHaveBeenLastCalledWith({ pageIndex: 3, pageSize: 2 });

    await user.click(screen.getByRole('button', { name: 'Página anterior' }));
    expect(onPaginationChange).toHaveBeenLastCalledWith({ pageIndex: 0, pageSize: 2 });

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }));
    expect(onPaginationChange).toHaveBeenLastCalledWith({ pageIndex: 2, pageSize: 2 });
  });

  it('deshabilita los controles de ida en la primera página y de vuelta en la última', () => {
    setupManualTable({ pageIndex: 0, pageCount: 1 });
    expect(screen.getByRole('button', { name: 'Primera página' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Página anterior' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Página siguiente' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Última página' })).toBeDisabled();
  });

  it('muestra skeletons mientras carga conservando la estructura de la tabla', () => {
    render(<DataTable columns={columns} data={rows} isLoading pageSize={2} />);
    expect(screen.getAllByRole('row')).toHaveLength(3); // 1 cabecera + 2 skeleton
  });

  it('presenta ErrorState con reintento cuando la consulta falla', async () => {
    const onRetry = vi.fn();
    render(<DataTable columns={columns} data={rows} error="No se pudo cargar la cola de exámenes." onRetry={onRetry} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('No se pudo cargar la cola de exámenes.');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Reintentar/ }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('muestra el EmptyState personalizado cuando no hay filas', () => {
    render(
      <DataTable
        columns={columns}
        data={[]}
        emptyState={<p>Estado vacío a medida</p>}
      />,
    );
    expect(screen.getByText('Estado vacío a medida')).toBeInTheDocument();
  });
});
