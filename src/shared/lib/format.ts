import { APP_META } from '@/shared/config/env';

/** Locale español de date-fns para relativos y formateo. */
export { es as dateEsLocale } from 'date-fns/locale';

const HAVANA_TZ = APP_META.timezone;

const absoluteFormatter = new Intl.DateTimeFormat('es-CU', {
  timeZone: HAVANA_TZ,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
});

const absoluteWithTimeFormatter = new Intl.DateTimeFormat('es-CU', {
  timeZone: HAVANA_TZ,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

const monthFormatter = new Intl.DateTimeFormat('es-CU', {
  timeZone: HAVANA_TZ,
  month: 'long',
  year: 'numeric',
});

/** Formato dd/MM/yyyy en zona horaria America/Havana. */
export function formatDate(value?: string | Date | null): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return '—';
  return absoluteFormatter.format(date);
}

/** Formato dd/MM/yyyy HH:mm en zona horaria America/Havana. */
export function formatDateTime(value?: string | Date | null): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return '—';
  return absoluteWithTimeFormatter.format(date);
}

/** "marzo 2025" en zona horaria America/Havana. */
export function formatMonth(value: string): string {
  const date = new Date(`${value}-01T12:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return monthFormatter.format(date);
}

/** Porcentaje entero con símbolo %. */
export function formatPercent(value: number, fractionDigits = 0): string {
  return `${value.toFixed(fractionDigits)}%`;
}

/**
 * Duración legible en español a partir de segundos: "X min" o "X h Y min".
 * Contrato del dashboard: `avgResolutionTimeSeconds` llega en segundos y 0
 * significa "sin exámenes resueltos" (no se muestra "menos de 1 min").
 */
export function formatDuration(totalSeconds: number): string {
  if (!Number.isFinite(totalSeconds) || totalSeconds <= 0) return '0 min';
  const minutes = Math.round(totalSeconds / 60);
  if (minutes < 1) return 'menos de 1 min';
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${minutes} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

/** Nombre completo de un usuario. */
export function fullName(user: { firstName: string; lastName: string }): string {
  return `${user.firstName} ${user.lastName}`.trim();
}

/** Iniciales para avatares. */
export function initials(user: { firstName: string; lastName: string }): string {
  return `${user.firstName.charAt(0)}${user.lastName.charAt(0)}`.toUpperCase();
}

/**
 * Normaliza cadenas para búsquedas (minúsculas y sin acentos).
 */
export function normalizeText(value: string): string {
  return value
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
}
