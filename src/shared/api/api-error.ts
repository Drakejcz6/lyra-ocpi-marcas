import type { ApiErrorShape, ApiErrorCode } from '@/shared/types';

/**
 * Error de API normalizado. Toda la app maneja esta única forma de error.
 */
export class ApiError extends Error implements ApiErrorShape {
  code: ApiErrorCode;
  status?: number;
  details?: unknown;

  constructor(code: ApiErrorCode, message: string, status?: number, details?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

/** Mensaje de error amigable en español a partir de cualquier excepción. */
export function normalizeError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  if (typeof error === 'string') return new ApiError('UNKNOWN', error);
  return new ApiError(
    'UNKNOWN',
    'Ocurrió un error inesperado. Intente nuevamente.',
    undefined,
    error,
  );
}
