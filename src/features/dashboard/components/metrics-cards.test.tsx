/**
 * Tests de las tarjetas de indicadores del panel (presentacional puro).
 * Estados cubiertos: carga (skeletons), vacío (todo a 0), error con reintento
 * y éxito con formateo de duración ("X min" / "X h Y min", contrato del
 * dashboard: avgResolutionTimeSeconds en segundos).
 */
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { MetricsCards } from '@/features/dashboard/components/metrics-cards';
import { buildDashboardSummary } from '@/test/factories';

describe('MetricsCards — estados del panel', () => {
  it('muestra los cuatro indicadores con el valor y la pista del contrato', () => {
    render(<MetricsCards summary={buildDashboardSummary()} isLoading={false} isError={false} onRetry={vi.fn()} />);
    const section = screen.getByRole('region', { name: 'Indicadores del panel' });
    expect(section).toBeInTheDocument();
    expect(screen.getByText('Solicitudes pendientes')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(screen.getByText('Análisis en proceso')).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByText('Casos de baja confianza')).toBeInTheDocument();
    expect(screen.getByText('5')).toBeInTheDocument();
    // 8100 s = 2 h 15 min (formato español del dashboard).
    expect(screen.getByText('Tiempo promedio de resolución')).toBeInTheDocument();
    expect(screen.getByText('2 h 15 min')).toBeInTheDocument();
  });

  it('presenta skeletons mientras carga (aria-busy, sin datos)', () => {
    render(<MetricsCards isLoading isError={false} onRetry={vi.fn()} />);
    const busy = screen.getByRole('region', { name: 'Indicadores del panel' });
    expect(busy).toHaveAttribute('aria-busy', 'true');
    expect(screen.queryByText('Solicitudes pendientes')).not.toBeInTheDocument();
  });

  it('muestra el estado vacío cuando todos los indicadores valen 0', () => {
    render(
      <MetricsCards
        summary={buildDashboardSummary({
          totalPending: 0,
          totalInAnalysis: 0,
          totalLowConfidence: 0,
          avgResolutionTimeSeconds: 0,
        })}
        isLoading={false}
        isError={false}
        onRetry={vi.fn()}
      />,
    );
    expect(screen.getByText('Aún no hay datos en el panel')).toBeInTheDocument();
    expect(screen.queryByText('Solicitudes pendientes')).not.toBeInTheDocument();
  });

  it('muestra el estado de error y dispara el reintento al pulsar el botón', async () => {
    const onRetry = vi.fn();
    render(<MetricsCards isLoading={false} isError onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('No se pudieron cargar las métricas del panel.');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Reintentar/ }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('formatea la duración media en minutos cuando es menor a una hora', () => {
    render(
      <MetricsCards summary={buildDashboardSummary({ avgResolutionTimeSeconds: 5400 })} isLoading={false} isError={false} onRetry={vi.fn()} />,
    );
    expect(screen.getByText('1 h 30 min')).toBeInTheDocument();
  });
});
