/**
 * Schemas Zod del dominio de usuarios: alta/edición de cuentas con
 * validación de nombre de usuario, correo, rol y contraseña opcional.
 */
import { z } from 'zod';

/** Formulario de creación/edición de usuario. */
export const userFormSchema = z.object({
  username: z
    .string()
    .min(3, 'Mínimo 3 caracteres.')
    .regex(/^[a-zA-Z0-9._-]+$/, 'Solo letras, números, punto, guion y guion bajo.'),
  firstName: z.string().min(2, 'Requerido.'),
  lastName: z.string().min(2, 'Requerido.'),
  email: z.string().email('Correo inválido.'),
  role: z.enum(['EXAMINER', 'SUPERVISOR', 'ADMIN']),
  password: z.string().min(8, 'Mínimo 8 caracteres.').optional().or(z.literal('')),
  isActive: z.boolean(),
});

export type UserFormValues = z.infer<typeof userFormSchema>;
