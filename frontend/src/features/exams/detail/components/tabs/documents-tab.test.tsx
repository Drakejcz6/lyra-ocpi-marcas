/**
 * Tests del tab de Documentación (validación del poder por OCR).
 *
 * Regla de negocio: la fecha de otorgamiento del poder debe ser ANTERIOR a la
 * fecha de presentación de la solicitud; en caso contrario la UI presenta el
 * banner rojo de "Coherencia de fechas" (role=alert). También se verifican las
 * cajas delimitadoras del OCR cuando el API las envía.
 */
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import { DocumentsTab } from '@/features/exams/detail/components/tabs/documents-tab';
import { buildExamDetail, isoDaysAgo } from '@/test/factories';
import { renderWithProviders } from '@/test/helpers/render-with-providers';
import type { PowerValidation } from '@/shared/types';

const api = vi.hoisted(() => ({
  powerValidation: vi.fn<(id: string) => Promise<PowerValidation>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({
    exams: { powerValidation: api.powerValidation },
    dashboard: { getSummary: vi.fn() },
  }),
}));

const exam = buildExamDetail({ filedAt: isoDaysAgo(25) });

function buildPower(overrides: Partial<PowerValidation> = {}): PowerValidation {
  return {
    documentName: 'poder-2025-0147.pdf',
    documentUrl: 'data:image/svg+xml;utf8,poder-fixture',
    ocrText: 'REPUBLICA DE CUBA\nPODER ESPECIAL',
    fields: {
      holderName: 'Empresa de Beneficio del Café',
      representativeName: 'Dra. Ana Martínez Reyes',
      powerNumber: 'POD-41237-2025',
      powerDate: isoDaysAgo(120).slice(0, 10),
      validUntil: null,
    },
    issues: [],
    boundingBoxes: [
      { field: 'holderName', label: 'Poderdante', x: 8, y: 22, width: 56, height: 6, confidence: 0.96 },
      { field: 'representativeName', label: 'Apoderado', x: 8, y: 31, width: 48, height: 6, confidence: 0.92 },
      { field: 'powerNumber', label: 'No. de expediente', x: 8, y: 48, width: 34, height: 5, confidence: 0.88 },
      { field: 'powerDate', label: 'Fecha', x: 62, y: 88, width: 28, height: 6, confidence: 0.9 },
    ],
    ocrConfidence: 93,
    ...overrides,
  };
}

beforeEach(() => {
  api.powerValidation.mockReset();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('DocumentsTab — coherencia de fechas del poder', () => {
  it('presenta el banner verde "Documentación válida" cuando el poder es anterior a la solicitud', async () => {
    api.powerValidation.mockResolvedValue(buildPower());
    renderWithProviders(<DocumentsTab examId={exam.id} exam={exam} />);

    const statusBanner = await screen.findByRole('status');
    expect(statusBanner).toHaveTextContent('Documentación válida');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('presenta el banner rojo de coherencia de fechas cuando el poder se otorga después de la solicitud', async () => {
    api.powerValidation.mockResolvedValue(
      buildPower({
        fields: {
          holderName: 'Empresa de Beneficio del Café',
          representativeName: 'Dra. Ana Martínez Reyes',
          powerNumber: 'POD-41237-2025',
          powerDate: isoDaysAgo(1).slice(0, 10), // posterior a filedAt (hace 25 días)
          validUntil: null,
        },
        issues: [
          {
            field: 'powerDate',
            message: 'La fecha del poder es posterior a la fecha de presentación de la solicitud.',
            severity: 'ERROR',
          },
        ],
      }),
    );
    renderWithProviders(<DocumentsTab examId={exam.id} exam={exam} />);

    const alerts = await screen.findAllByRole('alert');
    const coherenceAlert = alerts.find((node) => node.textContent?.includes('Coherencia de fechas'));
    expect(coherenceAlert).toBeDefined();
    expect(coherenceAlert).toHaveTextContent('La fecha del poder es posterior');
    expect(screen.getAllByText('Error en el poder').length).toBeGreaterThan(0);
  });
});

describe('DocumentsTab — cajas delimitadoras del OCR', () => {
  it('renderiza las bounding boxes con su etiqueta y confianza cuando el API las envía', async () => {
    api.powerValidation.mockResolvedValue(buildPower());
    renderWithProviders(<DocumentsTab examId={exam.id} exam={exam} />);

    expect(await screen.findByRole('img', { name: /Campo Poderdante, confianza 96%/ })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /Campo Apoderado, confianza 92%/ })).toBeInTheDocument();
    expect(screen.getAllByRole('img', { name: /^Campo / })).toHaveLength(4);
  });

  it('oculta las bounding boxes cuando el usuario desactiva "Resaltar campos OCR"', async () => {
    api.powerValidation.mockResolvedValue(buildPower());
    renderWithProviders(<DocumentsTab examId={exam.id} exam={exam} />);

    expect(await screen.findByRole('img', { name: /Campo Poderdante/ })).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('switch', { name: 'Resaltar campos detectados por OCR' }));
    // Re-consulta al documento vivo: el árbol anterior queda desmontado tras el toggle.
    expect(screen.queryByRole('img', { name: /^Campo / })).not.toBeInTheDocument();
  });
});
