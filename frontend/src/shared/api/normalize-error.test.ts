/**
 * Tests de normalización de errores:
 *  1. `normalizeError` (shared): ApiError pasa intacto; string/error/red →
 *     ApiError UNKNOWN con mensaje amigable en español.
 *  2. Interceptor de respuesta de HttpApiClient: mapea el status HTTP del
 *     contrato (401/403/404/409/5xx) a `ApiErrorCode` y preserva
 *     `{code, message, details}` del backend.
 */
import { AxiosError, AxiosHeaders } from 'axios';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiError, normalizeError } from '@/shared/api/api-error';
import { createHttpApiClient } from '@/shared/api/http-client';

/* ----------------------- mock del transport de axios ---------------------- */

const axiosMocks = vi.hoisted(() => {
  const interceptors = {
    request: { use: vi.fn() },
    response: { use: vi.fn() },
  };
  return {
    create: vi.fn(() => ({ interceptors })),
    interceptors,
  };
});

vi.mock('axios', async (importOriginal) => {
  const actual = await importOriginal<typeof import('axios')>();
  return {
    ...actual,
    default: { ...actual.default, create: axiosMocks.create },
    create: axiosMocks.create,
  };
});

/** Construye un AxiosError con (o sin) respuesta para simular fallos reales. */
function axiosErrorWith(status?: number, data?: unknown): AxiosError {
  const response =
    status === undefined
      ? undefined
      : ({
          status,
          statusText: 'Error',
          headers: new AxiosHeaders(),
          config: {},
          data,
        } as unknown as AxiosError['response']);
  return new AxiosError(
    status === undefined ? 'Network Error' : `Request failed with status code ${status}`,
    status === undefined ? AxiosError.ERR_NETWORK : AxiosError.ERR_BAD_REQUEST,
    undefined,
    undefined,
    response,
  );
}

/** Handler de error registrado por el interceptor del HttpApiClient real. */
function getResponseErrorHandler(): (error: unknown) => Promise<never> {
  // Import perezoso tras el mock: buildClient registra el interceptor en axios.create().
  const registration = axiosMocks.interceptors.response.use.mock.calls.at(0);
  if (!registration) {
    throw new Error('El interceptor de respuesta de HttpApiClient no se registró.');
  }
  return registration[1] as (error: unknown) => Promise<never>;
}

describe('normalizeError — errores puros (shared)', () => {
  it('devuelve el mismo ApiError sin envolverlo (passthrough del contrato)', () => {
    const original = new ApiError('CONFLICT', 'El dictamen está congelado.', 409, { reason: 'DRAFT_LOCKED' });
    const normalized = normalizeError(original);
    expect(normalized).toBe(original);
    expect(normalized.code).toBe('CONFLICT');
    expect(normalized.message).toBe('El dictamen está congelado.');
    expect(normalized.status).toBe(409);
  });

  it('convierte un error de cadena en ApiError UNKNOWN con ese mensaje', () => {
    const normalized = normalizeError('Solicitud fuera de horario');
    expect(normalized).toBeInstanceOf(ApiError);
    expect(normalized.code).toBe('UNKNOWN');
    expect(normalized.message).toBe('Solicitud fuera de horario');
  });

  it('convierte un error de red de Axios (sin response) en UNKNOWN con mensaje genérico y detalles', () => {
    const networkError = axiosErrorWith();
    const normalized = normalizeError(networkError);
    expect(normalized.code).toBe('UNKNOWN');
    expect(normalized.message).toBe('Ocurrió un error inesperado. Intente nuevamente.');
    expect(normalized.details).toBe(networkError);
  });

  it('convierte un Error desconocido en el mensaje genérico del contrato', () => {
    const normalized = normalizeError(new Error('fallo interno'));
    expect(normalized.code).toBe('UNKNOWN');
    expect(normalized.message).toBe('Ocurrió un error inesperado. Intente nuevamente.');
  });
});

describe('HttpApiClient — mapeo status HTTP → ApiErrorCode del contrato', () => {
  beforeEach(() => {
    // NO se usa vi.resetModules(): la clase ApiError debe mantener una única
    // identidad de módulo para que toBeInstanceOf funcione contra la que
    // importa este archivo de test.
    axiosMocks.interceptors.response.use.mockClear();
    axiosMocks.create.mockClear();
    // buildClient() registra el interceptor de respuesta contra el axios mockeado.
    createHttpApiClient();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  async function expectCodeForStatus(status: number, body: unknown, expectedCode: string): Promise<void> {
    const handler = getResponseErrorHandler();
    const rejection = (await handler(axiosErrorWith(status, body)).catch((error) => error)) as {
      code?: string;
      status?: number;
      message?: string;
      details?: unknown;
    };
    expect(rejection).toBeInstanceOf(ApiError);
    expect(rejection.code).toBe(expectedCode);
    expect(rejection.status).toBe(status);
  }

  it('mapea 401 con el cuerpo del contrato a UNAUTHORIZED conservando message y details', async () => {
    const handler = getResponseErrorHandler();
    const rejection = (await handler(axiosErrorWith(
      401,
      { code: 'UNAUTHORIZED', message: 'Sesión expirada.', details: { fields: { password: 'Revise.' } } },
    )).catch((error) => error)) as {
      code?: string;
      message?: string;
      details?: unknown;
    };
    expect(rejection).toBeInstanceOf(ApiError);
    expect(rejection.code).toBe('UNAUTHORIZED');
    expect(rejection.message).toBe('Sesión expirada.');
    expect(rejection.details).toEqual({ fields: { password: 'Revise.' } });
  });

  it('mapea 403 a FORBIDDEN', async () => {
    await expectCodeForStatus(403, { message: 'Acceso restringido al Administrador.' }, 'FORBIDDEN');
  });

  it('mapea 404 a NOT_FOUND y acepta el formato detail de DRF', async () => {
    const handler = getResponseErrorHandler();
    const rejection = (await handler(axiosErrorWith(404, { detail: 'No se encontró el examen.' })).catch(
      (error) => error,
    )) as { code?: string; message?: string; status?: number };
    expect(rejection).toBeInstanceOf(ApiError);
    expect(rejection.code).toBe('NOT_FOUND');
    expect(rejection.status).toBe(404);
    expect(rejection.message).toBe('No se encontró el examen.');
  });

  it('mapea 409 a CONFLICT', async () => {
    await expectCodeForStatus(409, { message: 'El dictamen está congelado.' }, 'CONFLICT');
  });

  it('mapea 500 a SERVER con mensaje institucional cuando el backend no envía message', async () => {
    const handler = getResponseErrorHandler();
    const rejection = await handler(axiosErrorWith(500, {})).catch((error) => error);
    expect(rejection.code).toBe('SERVER');
    expect(rejection.message).toBe('Error interno del servidor. Contacte al administrador.');
  });

  it('mapea un fallo sin respuesta (red caída) a NETWORK con el mensaje amigable', async () => {
    const handler = getResponseErrorHandler();
    const rejection = await handler(axiosErrorWith()).catch((error) => error);
    expect(rejection.code).toBe('NETWORK');
    expect(rejection.message).toBe('No se pudo conectar con el servidor. Verifique la red e intente nuevamente.');
    expect(rejection.status).toBeUndefined();
  });
});
