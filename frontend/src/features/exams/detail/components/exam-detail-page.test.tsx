/**
 * Test de integración de la página de Detalle de Examen: recorre las 7
 * pestañas (Resumen, Interferencias, Niza, Distintividad, Documentación,
 * Dictamen, Auditoría) con el Adapter mockeado y verifica el contenido clave
 * de cada una. Es la prueba que garantiza el flujo E2E de lectura del
 * examinador sobre datos del contrato.
 */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import { ExamDetailPage } from '@/features/exams/detail/components/exam-detail-page';
import {
  buildAuditEvent,
  buildExamDetail,
  buildInterference,
} from '@/test/factories';
import { renderWithProviders } from '@/test/helpers/render-with-providers';
import type { AuditEvent, DistinctivenessResult, Interference, NizaValidation, PowerValidation } from '@/shared/types';

const api = vi.hoisted(() => ({
  detail: vi.fn<(id: string) => Promise<unknown>>(),
  interferences: vi.fn<(id: string) => Promise<Interference[]>>(),
  nizaValidation: vi.fn<(id: string) => Promise<NizaValidation>>(),
  distinctiveness: vi.fn<(id: string) => Promise<DistinctivenessResult>>(),
  powerValidation: vi.fn<(id: string) => Promise<PowerValidation>>(),
  audit: vi.fn<(id: string) => Promise<AuditEvent[]>>(),
  startAnalysis: vi.fn<(id: string) => Promise<{ jobId: string }>>(),
  job: vi.fn<(jobId: string) => Promise<{ jobId: string; status: string; progress: number; stage?: string; result: { examId: string; aiConfidence: number } | null; error: string | null }>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({
    exams: {
      detail: api.detail,
      interferences: api.interferences,
      nizaValidation: api.nizaValidation,
      distinctiveness: api.distinctiveness,
      powerValidation: api.powerValidation,
      audit: api.audit,
      startAnalysis: api.startAnalysis,
      job: api.job,
    },
    dashboard: { getSummary: vi.fn() },
  }),
}));

const exam = buildExamDetail();
const TABS = ['Resumen', 'Interferencias', 'Clasificación Niza', 'Distintividad', 'Documentación', 'Dictamen', 'Feedback y auditoría'] as const;

/** Espera a que el detalle cargue (fin de los skeletons) antes de navegar tabs. */
async function renderAndWaitDetail(): Promise<void> {
  renderWithProviders(<ExamDetailPage examId={exam.id} />);
  await screen.findByRole('heading', { name: 'CAFÉ SIERRA MAESTRA' });
}

async function openTab(name: (typeof TABS)[number]): Promise<void> {
  const user = userEvent.setup();
  await user.click(screen.getByRole('tab', { name }));
}

const distinctivenessFixture: DistinctivenessResult = {
  level: 'MEDIUM',
  isGeneric: false,
  isDescriptive: true,
  isLackingDistinctiveness: false,
  confidence: 79,
  explanation: 'El signo contiene elementos descriptivos parciales, pero en su conjunto posee capacidad distintiva suficiente para diferenciar los productos/servicios en el mercado.',
  normativeReference: 'Ley No. 17 de 1999 "De Signos Distintivos" (Arts. 9-12).',
  suggestions: ['Proceder con el examen de interferencias.'],
};

const powerFixture: PowerValidation = {
  documentName: 'poder-2025-0147.pdf',
  documentUrl: 'data:image/svg+xml;utf8,poder-fixture',
  ocrText: 'REPUBLICA DE CUBA\nPODER ESPECIAL',
  fields: {
    holderName: 'Empresa de Beneficio del Café',
    representativeName: 'Dra. Ana Martínez Reyes',
    powerNumber: 'POD-41237-2025',
    powerDate: '2025-02-15',
    validUntil: null,
  },
  issues: [],
  boundingBoxes: [],
  ocrConfidence: 93,
};

beforeEach(() => {
  api.detail.mockResolvedValue(exam);
  api.interferences.mockResolvedValue([
    buildInterference({ score: 82, trademarkName: 'CAFÉ SIERRA' }),
    buildInterference({ id: 'exam-2025-0147-int-2', score: 41, trademarkName: 'SERRANO CAFÉ', similarityTypes: ['SEMANTIC'] }),
  ]);
  api.nizaValidation.mockResolvedValue({
    items: [
      { id: 'niza-1', term: 'Café molido', currentClass: 30, suggestedClass: 30, confidence: 91, isValid: true },
      { id: 'niza-2', term: 'GRANOS', currentClass: 30, suggestedClass: 31, confidence: 74, isValid: false, observation: 'El término clasifica mejor en la clase 31.' },
    ],
    overallConfidence: 64,
    allValid: false,
    summary: 'Se detectaron 1 término(s) con posible clasificación incorrecta.',
  });
  api.distinctiveness.mockResolvedValue(distinctivenessFixture);
  api.powerValidation.mockResolvedValue(powerFixture);
  api.audit.mockResolvedValue([buildAuditEvent(), buildAuditEvent({ id: 'aud-test-002', action: 'DRAFT_GENERATED' })]);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('ExamDetailPage — lanzamiento del análisis de IA', () => {
  it('lanza el análisis, muestra el progreso y refresca el expediente al terminar', async () => {
    api.startAnalysis.mockResolvedValue({ jobId: 'job-77' });
    api.job
      .mockResolvedValueOnce({ jobId: 'job-77', status: 'RUNNING', progress: 45, stage: 'Búsqueda de interferencias', result: null, error: null })
      .mockResolvedValueOnce({ jobId: 'job-77', status: 'DONE', progress: 100, stage: 'Análisis completado', result: { examId: exam.id, aiConfidence: 88 }, error: null });
    renderWithProviders(<ExamDetailPage examId={exam.id} />);

    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ejecutar análisis de inteligencia artificial' }));

    expect(api.startAnalysis).toHaveBeenCalledWith('exam-2025-0147');
    // La tarjeta de progreso aparece mientras el job está RUNNING.
    expect(await screen.findByText(/Búsqueda de interferencias/)).toBeInTheDocument();
    expect(screen.getByText('45%')).toBeInTheDocument();

    // El polling llega a DONE: la tarjeta desaparece y el botón se libera.
    await waitFor(
      () => expect(screen.queryByText(/El análisis se ejecuta en segundo plano/)).not.toBeInTheDocument(),
      { timeout: 3000 },
    );
    expect(api.job).toHaveBeenCalledWith('job-77');
    expect(screen.getByRole('button', { name: 'Ejecutar análisis de inteligencia artificial' })).toBeEnabled();
  });
});

describe('ExamDetailPage — navegación de las 7 pestañas', () => {
  it('renderiza el encabezado con el signo, estado y acciones de análisis', async () => {
    renderWithProviders(<ExamDetailPage examId={exam.id} />);
    expect(await screen.findByRole('heading', { name: 'CAFÉ SIERRA MAESTRA' })).toBeInTheDocument();
    expect(screen.getByText(/Expediente 2025-0147 · Clase Niza 30/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ejecutar análisis de inteligencia artificial' })).toBeEnabled();
    expect(screen.getAllByText('Análisis completado').length).toBeGreaterThan(0); // StatusBadge AI_COMPLETED
  });

  it('muestra el tab Resumen con datos de la solicitud y la recomendación de la IA', async () => {
    await renderAndWaitDetail();
    expect(screen.getAllByText('Datos de la solicitud').length).toBeGreaterThan(0);
    expect(screen.getAllByText('2025-0147').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Recomendación de la IA').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Confianza media (82%)').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Café molido').length).toBeGreaterThan(0);
  });

  it('lista las interferencias ordenadas por riesgo con su nivel', async () => {
    await renderAndWaitDetail();
    await openTab('Interferencias');
    const list = await screen.findByRole('list', { name: 'Interferencias detectadas' });
    expect(within(list).getAllByText('CAFÉ SIERRA').length).toBe(1);
    expect(within(list).getAllByText('Riesgo alto').length).toBe(1);
    expect(within(list).getAllByText('SERRANO CAFÉ').length).toBe(1);
    expect(within(list).getAllByText('Riesgo bajo').length).toBe(1);
    expect(screen.getAllByText('2 resultados').length).toBeGreaterThan(0);
  });

  it('marca la clasificación Niza como "Revisar" cuando hay términos inválidos', async () => {
    await renderAndWaitDetail();
    await openTab('Clasificación Niza');
    expect(await screen.findByText(/Revisar/)).toBeInTheDocument();
    expect(screen.getAllByText(/término\(s\) con posible clasificación incorrecta/).length).toBeGreaterThan(0);
  });

  it('presenta el nivel de distintividad con su confianza', async () => {
    await renderAndWaitDetail();
    await openTab('Distintividad');
    expect(await screen.findByText('Distintividad media')).toBeInTheDocument();
    expect(screen.getAllByText(/capacidad distintiva suficiente/).length).toBeGreaterThan(0);
  });

  it('muestra los campos detectados por OCR en la Documentación', async () => {
    await renderAndWaitDetail();
    await openTab('Documentación');
    expect(await screen.findByText('Campos detectados por OCR')).toBeInTheDocument();
    expect(screen.getAllByText('Empresa de Beneficio del Café').length).toBeGreaterThan(0);
    expect(screen.getAllByText('POD-41237-2025').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/poder-2025-0147\.pdf/).length).toBeGreaterThan(0); // título del SectionCard
  });

  it('solicita generar el borrador de dictamen cuando aún no existe', async () => {
    await renderAndWaitDetail();
    await openTab('Dictamen');
    expect(await screen.findByText('Aún no existe borrador')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Generar borrador de dictamen con la IA' })).toBeEnabled();
  });

  it('lista el historial de auditoría del expediente', async () => {
    await renderAndWaitDetail();
    await openTab('Feedback y auditoría');
    // "Análisis completado" aparece en el badge del encabezado y en la línea de tiempo.
    expect((await screen.findAllByText('Análisis completado')).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText('Borrador generado').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Lic. Yaima Rodríguez Pozo').length).toBeGreaterThan(0);
  });
});
