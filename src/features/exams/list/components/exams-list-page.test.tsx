/**
 * Tests de interacción de la cola de exámenes: búsqueda con debounce,
 * ordenamiento server-driven y paginación manual (contrato Paginated<T>).
 */
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import { ExamsListPage } from '@/features/exams/list/components/exams-list-page';
import { buildExamSummary } from '@/test/factories';
import { renderWithProviders } from '@/test/helpers/render-with-providers';
import type { ExamListParams, ExamSummary, Paginated } from '@/shared/types';

const api = vi.hoisted(() => ({
  list: vi.fn<(params?: ExamListParams) => Promise<Paginated<ExamSummary>>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({
    exams: { list: api.list },
    dashboard: { getSummary: vi.fn() },
  }),
}));

function paginated(results: ExamSummary[]): Paginated<ExamSummary> {
  return { count: 24, next: null, previous: null, results };
}

beforeEach(() => {
  api.list.mockReset();
  api.list.mockImplementation(async () => {
    // Fixture de filas idéntico en cada página: lo que varía por página es el
    // parámetro `page` del contrato, no el contenido simulado.
    const all = [
      buildExamSummary(),
      buildExamSummary({ id: 'exam-2025-0146', fileNumber: '2025-0146', trademarkName: 'HAVANA VIEJA GASTROBAR', nizaClass: 43, aiConfidence: 62 }),
      buildExamSummary({ id: 'exam-2025-0145', fileNumber: '2025-0145', trademarkName: 'VUELTA ABAJO', nizaClass: 34, aiConfidence: 88 }),
    ];
    return { count: 24, next: null, previous: null, results: all };
  });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('ExamsListPage — interacción con el servidor', () => {
  it('renderiza la cola con las filas y el total del contrato', async () => {
    renderWithProviders(<ExamsListPage />);
    expect(await screen.findByText('CAFÉ SIERRA MAESTRA')).toBeInTheDocument();
    // 24 en count, 3 filas simuladas: el indicador acota por pageSize (10).
    expect(screen.getByText('1-10 de 24 resultado(s)')).toBeInTheDocument();
    expect(api.list).toHaveBeenCalledWith(expect.objectContaining({ page: 1, pageSize: 10, ordering: '-filedAt' }));
  });

  it('envía la búsqueda al servidor tras el debounce de 400 ms', async () => {
    renderWithProviders(<ExamsListPage />);
    await screen.findByText('CAFÉ SIERRA MAESTRA');

    const user = userEvent.setup();
    await user.type(screen.getByRole('searchbox', { name: 'Buscar por expediente, marca o titular' }), 'cafe');
    // waitFor de RTL envuelve cada verificación en act(): el update del debounce,
    // el fetch y la resolución de la consulta quedan dentro de act (sin warnings).
    await waitFor(
      () => expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ search: 'cafe' })),
      { timeout: 1500 },
    );
  });

  it('solicita el ordenamiento por marca al servidor al pulsar el encabezado', async () => {
    renderWithProviders(<ExamsListPage />);
    await screen.findByText('CAFÉ SIERRA MAESTRA');

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Ordenar por Marca solicitada' }));
    await vi.waitFor(() =>
      expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ ordering: 'trademarkName' })),
    );

    await user.click(screen.getByRole('button', { name: 'Ordenar por Marca solicitada' }));
    await vi.waitFor(() =>
      expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ ordering: '-trademarkName' })),
    );
  });

  it('pagina de forma manual con el contrato Paginated (page 2)', async () => {
    renderWithProviders(<ExamsListPage />);
    await screen.findByText('CAFÉ SIERRA MAESTRA');

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Página siguiente' }));
    await vi.waitFor(() => expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 })));
    // El contador de páginas es server-driven: 24 registros / pageSize 10 = 3 páginas.
    expect(screen.getByText('Página 2 de 3')).toBeInTheDocument();
  });
});
