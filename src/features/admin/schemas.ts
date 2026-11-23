/**
 * Schemas Zod del dominio administrativo: motivo opcional del
 * re-entrenamiento manual (aprendizaje activo).
 */
import { z } from 'zod';

/** Formulario para iniciar un re-entrenamiento (motivo opcional). */
export const retrainSchema = z.object({
  reason: z.string().max(300, 'Máximo 300 caracteres.'),
});

export type RetrainFormValues = z.infer<typeof retrainSchema>;
