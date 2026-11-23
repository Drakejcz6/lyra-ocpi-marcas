import type { Role } from '@/shared/types';

export const ROLE_LABELS: Record<Role, string> = {
  EXAMINER: 'Examinador de Marcas',
  SUPERVISOR: 'Supervisor / Jefe de Departamento',
  ADMIN: 'Administrador',
};

export const ROLE_SHORT_LABELS: Record<Role, string> = {
  EXAMINER: 'Examinador',
  SUPERVISOR: 'Supervisor',
  ADMIN: 'Administrador',
};

/** Verifica si el rol tiene acceso a una ruta restringida. */
export function canAccess(role: Role | undefined, allowed?: Role[]): boolean {
  if (!allowed || allowed.length === 0) return true;
  if (!role) return false;
  return allowed.includes(role);
}

/** Examinador o superior: puede ejecutar análisis y decisiones. */
export function isExaminingRole(role: Role | undefined): boolean {
  return role === 'EXAMINER' || role === 'SUPERVISOR' || role === 'ADMIN';
}

/** Supervisor o Administrador. */
export function isSupervisorRole(role: Role | undefined): boolean {
  return role === 'SUPERVISOR' || role === 'ADMIN';
}

/** Solo Administrador: re-entrenamiento, rollback, usuarios, auditoría global. */
export function isAdminRole(role: Role | undefined): boolean {
  return role === 'ADMIN';
}
