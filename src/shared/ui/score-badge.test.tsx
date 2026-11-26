/**
 * Tests del componente ScoreBadge (src/shared/ui/bits.tsx).
 *
 * Umbrales del semáforo de confianza IA (política OCPI):
 *   score < 70  → peligro (rojo)   → "Confianza baja — revisión obligatoria"
 *   70-90       → advertencia      → "Confianza media — revisión recomendada"
 *   score > 90  → éxito (verde)    → "Confianza alta"
 *   null/undefined → neutro        → "Sin análisis"
 */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ScoreBadge } from '@/shared/ui/bits';

describe('ScoreBadge — umbrales del semáforo de confianza', () => {
  it.each([0, 69])(
    'marca como confianza baja (rojo, revisión obligatoria) con score %d%',
    (score) => {
      render(<ScoreBadge score={score} />);
      const badge = screen.getByRole('img', { name: `Confianza baja — revisión obligatoria: ${score}%` });
      expect(badge).toHaveTextContent(`${score}%`);
      expect(badge).toHaveClass('bg-red-100');
    },
  );

  it.each([70, 71, 90])(
    'marca como confianza media (ámbar, revisión recomendada) con score %d%',
    (score) => {
      render(<ScoreBadge score={score} />);
      const badge = screen.getByRole('img', { name: `Confianza media — revisión recomendada: ${score}%` });
      expect(badge).toHaveTextContent(`${score}%`);
      expect(badge).toHaveClass('bg-amber-100');
    },
  );

  it.each([91, 100])('marca como confianza alta (verde) con score %d%', (score) => {
    render(<ScoreBadge score={score} />);
    const badge = screen.getByRole('img', { name: `Confianza alta: ${score}%` });
    expect(badge).toHaveTextContent(`${score}%`);
    expect(badge).toHaveClass('bg-green-100');
  });

  it('muestra "Sin análisis" en tono neutro cuando el score es null', () => {
    render(<ScoreBadge score={null} />);
    const badge = screen.getByRole('img', { name: 'Sin análisis de IA' });
    expect(badge).toHaveTextContent('Sin análisis');
    expect(badge).toHaveClass('bg-muted');
    expect(badge).not.toHaveClass('bg-red-100');
  });

  it('muestra "Sin análisis" cuando el score es undefined', () => {
    render(<ScoreBadge score={undefined} />);
    expect(screen.getByRole('img', { name: 'Sin análisis de IA' })).toBeInTheDocument();
  });

  it('prefija la etiqueta contextual cuando se proporciona (ej: "Score global: 82%")', () => {
    render(<ScoreBadge score={82} label="Score global" />);
    const badge = screen.getByRole('img', { name: 'Confianza media — revisión recomendada: 82%' });
    expect(badge).toHaveTextContent('Score global: 82%');
  });
});
