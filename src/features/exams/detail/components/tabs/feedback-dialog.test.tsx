/**
 * Tests del DecisionDialog (diálogo human-in-the-loop de Corregir/Rechazar).
 *
 * Validación clave del negocio: la justificación es OBLIGATORIA con mínimo de
 * 20 caracteres (decisionFormSchema, Zod) para corregir o rechazar la
 * recomendación de la IA; el texto alimenta la auditoría y el re-entrenamiento.
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { DecisionDialog } from '@/features/exams/detail/components/tabs/feedback-dialog';

const JUSTIFICACION_VALIDA = 'La similitud fonética con la marca registrada es concluyente.';
const JUSTIFICACION_19 = 'a'.repeat(19); // exactamente 19 caracteres
const ERROR_MINIMO = 'La justificación es obligatoria (mínimo 20 caracteres) para corregir o rechazar.';

function renderDialog(overrides: Partial<Parameters<typeof DecisionDialog>[0]> = {}) {
  const onSubmit = vi.fn();
  const onOpenChange = vi.fn();
  render(
    <DecisionDialog
      mode="correct"
      open
      onOpenChange={onOpenChange}
      onSubmit={onSubmit}
      isPending={false}
      {...overrides}
    />,
  );
  return { onSubmit, onOpenChange };
}

async function submitForm(): Promise<void> {
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: /Registrar/ }));
}

describe('DecisionDialog — validación de la justificación obligatoria', () => {
  it('muestra error cuando se corrige sin justificación', async () => {
    const { onSubmit } = renderDialog({ mode: 'correct' });
    await submitForm();
    expect(await screen.findByText(ERROR_MINIMO)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('muestra error cuando la justificación tiene menos de 20 caracteres (19 exactos)', async () => {
    const { onSubmit } = renderDialog({ mode: 'correct' });
    const user = userEvent.setup();
    await user.type(screen.getByRole('textbox', { name: 'Justificación de la corrección (obligatoria)' }), JUSTIFICACION_19);
    await submitForm();
    expect(await screen.findByText(ERROR_MINIMO)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('registra la corrección cuando la justificación tiene 20 caracteres', async () => {
    const { onSubmit } = renderDialog({ mode: 'correct' });
    const user = userEvent.setup();
    await user.type(screen.getByRole('textbox', { name: 'Justificación de la corrección (obligatoria)' }), 'a'.repeat(20));
    await submitForm();
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith({ justification: 'a'.repeat(20), correctedData: undefined });
  });

  it('incluye los datos corregidos como notas en modo "correct"', async () => {
    const { onSubmit } = renderDialog({ mode: 'correct' });
    const user = userEvent.setup();
    await user.type(screen.getByRole('textbox', { name: 'Justificación de la corrección (obligatoria)' }), JUSTIFICACION_VALIDA);
    await user.type(screen.getByLabelText('Datos corregidos (opcional, texto libre)'), 'Lista de productos ajustada a la clase 30');
    await submitForm();
    expect(onSubmit).toHaveBeenCalledWith({
      justification: JUSTIFICACION_VALIDA,
      correctedData: { notas: 'Lista de productos ajustada a la clase 30' },
    });
  });

  it('exige justificación también al rechazar (mínimo 20 caracteres)', async () => {
    const { onSubmit } = renderDialog({ mode: 'reject' });
    await submitForm();
    expect(await screen.findByText(ERROR_MINIMO)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('registra el rechazo con justificación válida', async () => {
    const { onSubmit } = renderDialog({ mode: 'reject' });
    const user = userEvent.setup();
    await user.type(screen.getByRole('textbox', { name: 'Justificación del rechazo (obligatoria)' }), JUSTIFICACION_VALIDA);
    await user.click(screen.getByRole('button', { name: 'Registrar rechazo' }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith({ justification: JUSTIFICACION_VALIDA, correctedData: undefined });
  });

  it('deshabilita el envío y muestra "Procesando…" mientras la mutación está pendiente', () => {
    renderDialog({ isPending: true, mode: 'correct' });
    const submit = screen.getByRole('button', { name: 'Registrar corrección' });
    expect(submit).toBeDisabled();
    expect(submit).toHaveTextContent('Procesando…');
    expect(screen.getByRole('button', { name: 'Cancelar y cerrar el diálogo' })).toBeDisabled();
  });

  it('presenta el mensaje de error de la mutación con role="alert"', () => {
    renderDialog({
      mode: 'reject',
      errorMessage: 'El dictamen está congelado: el examen tiene una decisión final registrada.',
    });
    expect(screen.getByRole('alert')).toHaveTextContent('El dictamen está congelado');
  });

  it('informa onOpenChange(false) al cancelar el diálogo', async () => {
    const { onOpenChange } = renderDialog({ mode: 'reject' });
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Cancelar y cerrar el diálogo' }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
