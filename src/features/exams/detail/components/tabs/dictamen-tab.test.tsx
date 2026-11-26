/**
 * Tests del tab Dictamen (corazón del human-in-the-loop):
 *  1. Generación del borrador con IA: la caché se llena vía mutation y el
 *     formulario aparece versionado.
 *  2. Flujo de aceptación: ConfirmDialog → useDecision + useFeedback con
 *     clave de idempotencia.
 */
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

import { DictamenTab } from '@/features/exams/detail/components/tabs/dictamen-tab';
import { buildDraftDictamen, buildExamDetail } from '@/test/factories';
import { renderWithProviders } from '@/test/helpers/render-with-providers';
import type { DecisionPayload, DraftDictamen, DraftUpdatePayload, FeedbackPayload } from '@/shared/types';

const api = vi.hoisted(() => ({
  generateDraft: vi.fn<(id: string) => Promise<DraftDictamen>>(),
  updateDraft: vi.fn<(id: string, payload: DraftUpdatePayload) => Promise<DraftDictamen>>(),
  decision: vi.fn<(id: string, payload: DecisionPayload, options: { idempotencyKey: string }) => Promise<{ ok: boolean }>>(),
  feedback: vi.fn<(id: string, payload: FeedbackPayload, options: { idempotencyKey: string }) => Promise<{ ok: boolean }>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({
    exams: {
      generateDraft: api.generateDraft,
      updateDraft: api.updateDraft,
      decision: api.decision,
      feedback: api.feedback,
    },
    dashboard: { getSummary: vi.fn() },
  }),
}));

const exam = buildExamDetail();
const draft = buildDraftDictamen();

beforeEach(() => {
  api.generateDraft.mockReset();
  api.updateDraft.mockReset();
  api.decision.mockReset();
  api.feedback.mockReset();
  api.generateDraft.mockResolvedValue(draft);
  api.updateDraft.mockResolvedValue(draft);
  api.decision.mockResolvedValue({ ok: true });
  api.feedback.mockResolvedValue({ ok: true });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('DictamenTab — generación del borrador', () => {
  it('presenta el estado vacío y genera el borrador v1 al pulsar el botón', async () => {
    renderWithProviders(<DictamenTab exam={exam} />);
    const user = userEvent.setup();

    expect(await screen.findByText('Aún no existe borrador')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Generar borrador de dictamen con la IA' }));

    expect(await screen.findByText('Borrador de dictamen — IA v1')).toBeInTheDocument();
    expect(api.generateDraft).toHaveBeenCalledWith('exam-2025-0147');
    expect(screen.getByDisplayValue(draft.conclusion)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Guardar correcciones del borrador de dictamen' })).toBeDisabled();
  });
});

describe('DictamenTab — decisión del examinador', () => {
  it('registra la aceptación vía diálogo de confirmación y envía decisión + feedback', async () => {
    // Sembrar el borrador en la caché de la consulta useDraft:
    const { queryClient } = renderWithProviders(<DictamenTab exam={exam} />);
    queryClient.setQueryData(['exams', 'draft', exam.id], draft);

    const user = userEvent.setup();
    expect(await screen.findByText('Borrador de dictamen — IA v1')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Aceptar la recomendación de la IA' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(within(dialog).getByText(/¿Aceptar la recomendación de la IA\?/)).toBeInTheDocument();

    await user.click(within(dialog).getByRole('button', { name: 'Aceptar y registrar' }));

    await vi.waitFor(() => expect(api.decision).toHaveBeenCalledTimes(1));
    const [decisionId, decisionPayload, decisionOptions] = api.decision.mock.calls[0] as unknown as [
      string,
      DecisionPayload,
      { idempotencyKey: string },
    ];
    expect(decisionId).toBe('exam-2025-0147');
    expect(decisionPayload.decision).toBe('accept');
    expect(decisionOptions.idempotencyKey).toMatch(/^[0-9a-f-]{36}$/);

    await vi.waitFor(() => expect(api.feedback).toHaveBeenCalledTimes(1));
    expect(api.feedback.mock.calls[0]?.[1]?.decision).toBe('accept');
  });

  it('abre el diálogo de corrección con justificación obligatoria', async () => {
    const { queryClient } = renderWithProviders(<DictamenTab exam={exam} />);
    queryClient.setQueryData(['exams', 'draft', exam.id], draft);

    const user = userEvent.setup();
    await screen.findByText('Borrador de dictamen — IA v1');
    await user.click(screen.getByRole('button', { name: 'Corregir la recomendación con una justificación obligatoria' }));

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Corregir la recomendación')).toBeInTheDocument();
    expect(within(dialog).getByRole('textbox', { name: 'Justificación de la corrección (obligatoria)' })).toBeInTheDocument();
  });

  it('guarda las correcciones del examinador como nueva versión del borrador', async () => {
    const edited: DraftDictamen = { ...draft, version: 2, editedBy: 'Yaima Rodríguez Pozo', editedAt: draft.generatedAt };
    api.updateDraft.mockResolvedValue(edited);
    const { queryClient } = renderWithProviders(<DictamenTab exam={exam} />);
    queryClient.setQueryData(['exams', 'draft', exam.id], draft);

    const user = userEvent.setup();
    await screen.findByText('Borrador de dictamen — IA v1');

    const conclusion = screen.getByRole('textbox', { name: 'Conclusión del dictamen' });
    await user.clear(conclusion);
    await user.type(conclusion, 'Se propone otorgar el registro tras reducir la lista de productos a la clase 30.');
    await user.click(screen.getByRole('button', { name: 'Guardar correcciones del borrador de dictamen' }));

    await vi.waitFor(() => expect(api.updateDraft).toHaveBeenCalledTimes(1));
    const [updateId, updatePayload] = api.updateDraft.mock.calls[0] as unknown as [string, DraftUpdatePayload];
    expect(updateId).toBe('exam-2025-0147');
    expect(updatePayload.conclusion).toContain('reducir la lista de productos');
    expect(Array.isArray(updatePayload.legalBasis)).toBe(true);
  });

  it('regenera el borrador tras confirmar en el diálogo (crea la versión siguiente)', async () => {
    const regenerated: DraftDictamen = { ...draft, version: 2 };
    api.generateDraft.mockResolvedValue(regenerated);
    const { queryClient } = renderWithProviders(<DictamenTab exam={exam} />);
    queryClient.setQueryData(['exams', 'draft', exam.id], draft);

    const user = userEvent.setup();
    await screen.findByText('Borrador de dictamen — IA v1');
    await user.click(screen.getByRole('button', { name: 'Regenerar el borrador de dictamen con la IA' }));

    const dialog = await screen.findByRole('alertdialog');
    expect(within(dialog).getByText('¿Regenerar el borrador?')).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Regenerar' }));

    await vi.waitFor(() => expect(api.generateDraft).toHaveBeenCalledTimes(1));
    expect(await screen.findByText('Borrador de dictamen — IA v2')).toBeInTheDocument();
  });
});
