/**
 * Schemas Zod del dominio "exams": formularios de dictamen y decisiones
 * human-in-the-loop (la corrección/rechazo exige justificación).
 */
import { z } from 'zod';

/** Formulario del borrador de dictamen (editable por el examinador). */
export const dictamenSchema = z.object({
  recommendation: z.enum(['APPROVE', 'REJECT', 'OBSERVE']),
  conclusion: z.string().min(20, 'La conclusión debe tener al menos 20 caracteres.'),
  analysis: z.string().min(20, 'El análisis debe tener al menos 20 caracteres.'),
  legalBasisText: z.string().min(1, 'Incluya al menos una base legal (una por línea).'),
});

export type DictamenFormValues = z.infer<typeof dictamenSchema>;

/** Justificación para Corregir/Rechazar (obligatoria y con mínimo). */
export const decisionFormSchema = z.object({
  justification: z
    .string()
    .min(20, 'La justificación es obligatoria (mínimo 20 caracteres) para corregir o rechazar.')
    .max(1000, 'Máximo 1000 caracteres.'),
});

export type DecisionFormValues = z.infer<typeof decisionFormSchema>;
