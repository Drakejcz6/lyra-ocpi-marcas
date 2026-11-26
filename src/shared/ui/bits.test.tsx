/**
 * Tests del resto de componentes presentacionales de bits.tsx:
 * ConfidenceBanner (política human-in-the-loop por umbral), TrendBadge,
 * EmptyState y ErrorState. Cada rama del semáforo de confianza es una
 * regla de negocio documentada (<70 obligatoria, 70-90 recomendada, >90 alta).
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { ConfidenceBanner, EmptyState, ErrorState, TrendBadge } from '@/shared/ui/bits';

describe('ConfidenceBanner — política de revisión humana por umbral', () => {
  it('indica que aún no existe análisis cuando la confianza es null', () => {
    render(<ConfidenceBanner confidence={null} />);
    const status = screen.getByRole('status');
    expect(status).toHaveTextContent('Aún no existe análisis de IA');
    expect(status).toHaveTextContent('Ejecute el análisis automático');
  });

  it('exige revisión humana obligatoria por debajo del 70%', () => {
    render(<ConfidenceBanner confidence={62} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Revisión humana obligatoria');
    expect(alert).toHaveTextContent('por debajo del umbral del 70%');
  });

  it('recomienda validar criterios en la franja 70-90%', () => {
    render(<ConfidenceBanner confidence={82} />);
    const status = screen.getByRole('status');
    expect(status).toHaveTextContent('Confianza media (82%)');
    expect(status).toHaveTextContent('Se recomienda validar cada criterio');
  });

  it('muestra confianza alta por encima del 90% con nota según el rol', () => {
    render(<ConfidenceBanner confidence={94} roleCanAutoApprove />);
    const status = screen.getByRole('status');
    expect(status).toHaveTextContent('Confianza alta (94%)');
    expect(status).toHaveTextContent('opción opcional de aprobación automática');
  });

  it('recuerda que la decisión final es del examinador sin privilegio de aprobación', () => {
    render(<ConfidenceBanner confidence={94} />);
    expect(screen.getByRole('status')).toHaveTextContent('La decisión final es del examinador.');
  });
});

describe('TrendBadge — indicador direccional', () => {
  it('muestra tendencia positiva con flecha ascendente', () => {
    render(<TrendBadge value={4.2} />);
    const badge = screen.getByText('+4.2%').closest('span') as HTMLElement;
    expect(badge).toHaveClass('bg-green-100');
    expect(badge.querySelector('svg')?.classList.contains('rotate-180')).toBe(false);
  });

  it('muestra tendencia negativa invertida', () => {
    render(<TrendBadge value={-1.5} />);
    const badge = screen.getByText('-1.5%').closest('span') as HTMLElement;
    expect(badge).toHaveClass('bg-red-100');
    expect(badge.querySelector('svg')?.classList.contains('rotate-180')).toBe(true);
  });

  it('soporta sufijo distinto del porcentaje', () => {
    render(<TrendBadge value={2} suffix=" días" />);
    expect(screen.getByText('+2 días')).toBeInTheDocument();
  });
});

describe('EmptyState y ErrorState — estados de fallo y vacío', () => {
  it('EmptyState renderiza título, descripción y acción opcional', () => {
    render(
      <EmptyState
        title="Sin casos de baja confianza"
        description="Todos los análisis superan el umbral."
        action={<button type="button">Ver historial</button>}
      />,
    );
    expect(screen.getByText('Sin casos de baja confianza')).toBeInTheDocument();
    expect(screen.getByText('Todos los análisis superan el umbral.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ver historial' })).toBeInTheDocument();
  });

  it('ErrorState muestra el mensaje y permite reintentar', async () => {
    const onRetry = vi.fn();
    render(<ErrorState message="No se pudo cargar la cola." onRetry={onRetry} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Error al cargar los datos');
    expect(alert).toHaveTextContent('No se pudo cargar la cola.');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Reintentar/ }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('ErrorState sin retry no renderiza el botón y usa el mensaje genérico', () => {
    render(<ErrorState />);
    expect(screen.getByRole('alert')).toHaveTextContent('Ocurrió un error inesperado. Intente nuevamente.');
    expect(screen.queryByRole('button', { name: /Reintentar/ })).not.toBeInTheDocument();
  });
});
