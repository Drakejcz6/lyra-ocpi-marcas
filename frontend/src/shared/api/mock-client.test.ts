/**
 * Tests de integración del MockApiClient (contrato ApiClient completo).
 *
 * Estrategia:
 *  - Estado FRESCO por test: `vi.resetModules()` + import dinámico de
 *    `mock-client.ts` recrea el estado en memoria (exámenes semilla, jobs,
 *    auditoría) sin fugas entre casos.
 *  - Timers FALSOS con fecha fija (`2025-06-15T12:00:00Z`): la latencia
 *    simulada de `delay()` y los ticks de los jobs (análisis, retrain, lote)
 *    se avanzan con `advanceTimersByTimeAsync`, así la suite corre en
 *    milisegundos y `nowIso()`/`daysAgoIso()` son deterministas.
 *  - `Math.random` espiado a 0.5: elimina la rama aleatoria del lote
 *    (fallará 12 % de archivos limpios) para tests reproducibles.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

type MockClient = (typeof import('@/shared/api/mock-client'))['mockClient'];

const IDENTITY_KEY = { idempotencyKey: 'idem-0000-0000' } as const;

let client: MockClient;

/** Importa el módulo de nuevo tras resetModules → estado en memoria limpio. */
async function importFreshClient(): Promise<MockClient> {
  vi.resetModules();
  const mod = await import('@/shared/api/mock-client');
  return mod.mockClient;
}

/** Avanza los timers falsos y devuelve el control (flush de promesas). */
async function advance(ms: number): Promise<void> {
  await vi.advanceTimersByTimeAsync(ms);
}

/** Ejecuta una llamada al cliente simulando su latencia con timers falsos. */
async function call<T>(operation: () => Promise<T>, maxDelayMs = 1200): Promise<T> {
  const pending = operation();
  // Silencia el rechazo mientras avanzan los timers: el await real de abajo
  // propaga el error al test (evita unhandledRejection entre ambos puntos).
  pending.catch(() => undefined);
  await advance(maxDelayMs);
  return pending;
}

async function expectApiError(
  operation: () => Promise<unknown>,
  expected: { code?: string; status?: number; message?: string },
): Promise<void> {
  let rejection: unknown;
  try {
    await call(operation);
    throw new Error('La operación debía rechazar con ApiError');
  } catch (error) {
    rejection = error;
  }
  expect(rejection).toBeInstanceOf(Object);
  const apiError = rejection as { code?: string; status?: number; message?: string };
  expect(apiError.code).toBe(expected.code);
  if (expected.status !== undefined) expect(apiError.status).toBe(expected.status);
  if (expected.message !== undefined) expect(apiError.message).toContain(expected.message);
}

async function loginAs(username: 'examinador' | 'supervisor' | 'admin' | 'm.delgado' = 'examinador'): Promise<void> {
  await call(() => client.auth.login({ username, password: 'ocpi2025' }));
}

beforeEach(async () => {
  vi.useFakeTimers({ now: new Date('2025-06-15T12:00:00Z') });
  vi.spyOn(Math, 'random').mockReturnValue(0.5);
  client = await importFreshClient();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

/* --------------------------------- auth ---------------------------------- */

describe('mockClient.auth', () => {
  it('inicia sesión con credenciales válidas y devuelve el usuario institucional', async () => {
    const response = await call(() => client.auth.login({ username: 'examinador', password: 'ocpi2025' }));
    expect(response.user.username).toBe('examinador');
    expect(response.user.role).toBe('EXAMINER');
    expect(response.user.isActive).toBe(true);
    expect(response.access).toMatch(/^mock-jwt\./);
    expect(response.refresh).toBeTruthy();
  });

  it('recupera el usuario autenticado vía /me tras el login', async () => {
    await loginAs('supervisor');
    const user = await call(() => client.auth.me());
    expect(user.username).toBe('supervisor');
    expect(user.role).toBe('SUPERVISOR');
  });

  it('rechaza credenciales incorrectas con UNAUTHORIZED y mensaje del contrato', async () => {
    await expectApiError(() => client.auth.login({ username: 'examinador', password: 'no-es' }), {
      code: 'UNAUTHORIZED',
      status: 401,
      message: 'Usuario o contraseña incorrectos.',
    });
  });

  it('rechaza el login de un usuario inactivo con FORBIDDEN (403)', async () => {
    await expectApiError(() => client.auth.login({ username: 'm.delgado', password: 'ocpi2025' }), {
      code: 'FORBIDDEN',
      status: 403,
      message: 'inactivo',
    });
  });

  it('exige sesión para consultar exámenes (UNAUTHORIZED sin login)', async () => {
    await expectApiError(() => client.exams.list({}), { code: 'UNAUTHORIZED', status: 401 });
  });
});

/* --------------------------------- exams --------------------------------- */

describe('mockClient.exams.list — filtros, búsqueda, paginación y orden', () => {
  it('filtra por estado del examen', async () => {
    await loginAs();
    const page = await call(() => client.exams.list({ status: 'IN_REVIEW' }));
    expect(page.count).toBeGreaterThan(0);
    expect(page.results).toHaveLength(page.count);
    for (const exam of page.results) expect(exam.status).toBe('IN_REVIEW');
  });

  it('filtra por clase de Niza', async () => {
    await loginAs();
    const page = await call(() => client.exams.list({ nizaClass: 43 }));
    // Semillas en clase 43: 0146, 0137, 0133, 0129, 0125.
    expect(page.count).toBe(5);
    for (const exam of page.results) expect(exam.nizaClass).toBe(43);
  });

  it('busca por texto normalizando acentos y mayúsculas', async () => {
    await loginAs();
    const page = await call(() => client.exams.list({ search: 'cafe sierra' }));
    expect(page.count).toBe(1);
    expect(page.results[0]?.trademarkName).toBe('CAFÉ SIERRA MAESTRA');
  });

  it('pagina con page/pageSize conservando el count total (24 semillas)', async () => {
    await loginAs();
    const page2 = await call(() => client.exams.list({ page: 2, pageSize: 5 }));
    expect(page2.count).toBe(24);
    expect(page2.results).toHaveLength(5);
    expect(page2.previous).not.toBeNull();
    expect(page2.next).not.toBeNull();
  });

  it('ordena por filedAt ascendente cuando se pide sin prefijo "-"', async () => {
    await loginAs();
    const page = await call(() => client.exams.list({ ordering: 'filedAt' }));
    const dates = page.results.map((exam) => new Date(exam.filedAt).getTime());
    const sorted = [...dates].sort((a, b) => a - b);
    expect(dates).toEqual(sorted);
  });
});

describe('mockClient.exams — decisiones human-in-the-loop', () => {
  it('registra accept y mueve el examen a APPROVED con evento en el historial', async () => {
    await loginAs();
    const { ok } = await call(() =>
      client.exams.decision('exam-2025-0147', { decision: 'accept' }, IDENTITY_KEY),
    );
    expect(ok).toBe(true);
    const detail = await call(() => client.exams.detail('exam-2025-0147'));
    expect(detail.status).toBe('APPROVED');
    const lastEvent = detail.history.at(-1);
    expect(lastEvent?.status).toBe('APPROVED');
    expect(lastEvent?.actor).toContain('Yaima');
  });

  it('registra correct y pasa el examen a IN_REVIEW', async () => {
    await loginAs();
    await call(() =>
      client.exams.decision('exam-2025-0144', { decision: 'correct', justification: 'Corrijo la clase de un producto.' }, IDENTITY_KEY),
    );
    const detail = await call(() => client.exams.detail('exam-2025-0144'));
    expect(detail.status).toBe('IN_REVIEW');
  });

  it('registra reject y pasa el examen a REJECTED', async () => {
    await loginAs();
    await call(() =>
      client.exams.decision('exam-2025-0146', { decision: 'reject', justification: 'La similitud fonética es concluyente.' }, IDENTITY_KEY),
    );
    const detail = await call(() => client.exams.detail('exam-2025-0146'));
    expect(detail.status).toBe('REJECTED');
  });

  it('congela el borrador tras una decisión terminal: el siguiente PATCH responde 409', async () => {
    await loginAs();
    const draft = await call(() => client.exams.generateDraft('exam-2025-0147'), 1500);
    expect(draft.isFrozen).toBe(false);
    await call(() => client.exams.decision('exam-2025-0147', { decision: 'reject', justification: 'Riesgo alto de interferencia.' }, IDENTITY_KEY));
    await expectApiError(() => client.exams.updateDraft('exam-2025-0147', { conclusion: 'Nueva conclusión' }), {
      code: 'CONFLICT',
      status: 409,
      message: 'congelado',
    });
  });

  it('devuelve NOT_FOUND (404) para decisiones sobre exámenes inexistentes', async () => {
    await loginAs();
    await expectApiError(() => client.exams.decision('exam-9999', { decision: 'accept' }, IDENTITY_KEY), {
      code: 'NOT_FOUND',
      status: 404,
    });
  });

  it('feedback registra un evento de auditoría para el aprendizaje activo', async () => {
    await loginAs();
    const { ok } = await call(() =>
      client.exams.feedback('exam-2025-0146', { decision: 'reject', aiOutput: { score: 62 }, humanDecision: { status: 'reject' } }, IDENTITY_KEY),
    );
    expect(ok).toBe(true);
    const events = await call(() => client.exams.audit('exam-2025-0146'));
    expect(events.some((event) => event.action === 'FEEDBACK_REJECTED')).toBe(true);
  });
});

describe('mockClient.exams — borrador de dictamen', () => {
  it('genera el borrador v1 con la recomendación derivada del análisis', async () => {
    await loginAs();
    const draft = await call(() => client.exams.generateDraft('exam-2025-0147'), 1500);
    expect(draft.version).toBe(1);
    expect(draft.examId).toBe('exam-2025-0147');
    expect(draft.isFrozen).toBe(false);
    expect(['APPROVE', 'REJECT', 'OBSERVE']).toContain(draft.recommendation);
    expect(draft.legalBasis.length).toBeGreaterThan(0);
    // Reloj falso: el instante cae en el minuto fijo del día simulado
    // (el offset exacto depende de la latencia simulada ya avanzada).
    expect(draft.generatedAt).toMatch(/^2025-06-15T12:/);
  });

  it('exige análisis previo antes de generar el borrador (VALIDATION 422)', async () => {
    await loginAs();
    await expectApiError(() => client.exams.generateDraft('exam-2025-0148'), {
      code: 'VALIDATION',
      status: 422,
      message: 'análisis',
    });
  });
});

describe('mockClient.exams — job de análisis asíncrono', () => {
  it('avanza el job hasta DONE, actualiza el examen y registra la confianza', async () => {
    await loginAs();
    const { jobId } = await call(() => client.exams.startAnalysis('exam-2025-0148'));
    const running = await call(() => client.exams.job(jobId), 400);
    expect(['QUEUED', 'RUNNING']).toContain(running.status);
    // Ticks: primero a los 500 ms y luego cada 700-1200 ms; 30 s simulados bastan.
    await advance(30_000);
    const done = await call(() => client.exams.job(jobId), 400);
    expect(done.status).toBe('DONE');
    expect(done.progress).toBe(100);
    expect(done.result?.examId).toBe('exam-2025-0148');
    expect(done.result?.aiConfidence).toBeGreaterThan(0);
    const detail = await call(() => client.exams.detail('exam-2025-0148'));
    expect(detail.status).toBe('AI_COMPLETED');
    expect(detail.aiConfidence).toBe(done.result?.aiConfidence);
  });
});

/* ------------------------------- dashboard -------------------------------- */

describe('mockClient.dashboard.getSummary — contrato de /dashboard/summary', () => {
  it('devuelve el shape completo del DashboardSummary coherente con los exámenes', async () => {
    await loginAs();
    const summary = await call(() => client.dashboard.getSummary());
    // nowIso() sobre el reloj falso del día fijo (hora interna 12 UTC).
    expect(summary.lastUpdated).toMatch(/^2025-06-15T12:/);
    expect(summary.avgResolutionTimeSeconds).toBeGreaterThan(0);
    expect(summary.weeklySeries.length).toBeLessThanOrEqual(12);
    expect(summary.byNizaClass.length).toBeLessThanOrEqual(10);
    for (const point of summary.weeklySeries) {
      expect(point.week).toMatch(/^\d{4}-W\d{2}$/);
      expect(point.count).toBeGreaterThanOrEqual(0);
    }
    // Coherencia con la lista paginada (misma fuente de datos del mock):
    const pending = await call(() => client.exams.list({ status: 'PENDING', pageSize: 50 }));
    const queued = await call(() => client.exams.list({ status: 'QUEUED', pageSize: 50 }));
    expect(summary.totalPending).toBe(pending.count + queued.count);
    const low = await call(() => client.exams.list({ confidence: 'low', pageSize: 50 }));
    expect(summary.totalLowConfidence).toBe(low.count);
    const top = summary.byNizaClass[0];
    expect(top?.count).toBeGreaterThanOrEqual(summary.byNizaClass[1]?.count ?? 0);
  });
});

/* --------------------------------- admin ---------------------------------- */

describe('mockClient.admin — re-entrenamiento y rollback', () => {
  it('lanza el job de re-entrenamiento como admin y termina en DONE creando versión SHADOW', async () => {
    await loginAs('admin');
    const { jobId } = await call(() => client.admin.retrain('pruebas unitarias'), 1500);
    await advance(30_000);
    // El estado del job se consulta por la misma cola que el análisis (contrato /jobs/{id}).
    const job = await call(() => client.exams.job(jobId), 400);
    expect(job.status).toBe('DONE');
    const versions = await call(() => client.admin.modelVersions());
    const newest = versions[0];
    expect(newest?.status).toBe('SHADOW');
    expect(newest?.notes).toContain('pruebas unitarias');
  });

  it('prohíbe el re-entrenamiento a un examinador (FORBIDDEN 403)', async () => {
    await loginAs();
    await expectApiError(() => client.admin.retrain('motivo'), { code: 'FORBIDDEN', status: 403 });
  });

  it('rollback activa la versión objetivo y archiva la que estaba activa', async () => {
    await loginAs('admin');
    const before = await call(() => client.admin.modelVersions());
    expect(before.find((version) => version.id === 'mv-002')?.status).toBe('ACTIVE');
    const rolledBack = await call(() => client.admin.rollback('mv-001'));
    expect(rolledBack.status).toBe('ACTIVE');
    const after = await call(() => client.admin.modelVersions());
    expect(after.find((version) => version.id === 'mv-001')?.status).toBe('ACTIVE');
    expect(after.find((version) => version.id === 'mv-002')?.status).toBe('ARCHIVED');
  });

  it('responde NOT_FOUND al revertir una versión inexistente', async () => {
    await loginAs('admin');
    await expectApiError(() => client.admin.rollback('mv-no-existe'), { code: 'NOT_FOUND', status: 404 });
  });
});

/* --------------------------------- batch ---------------------------------- */

describe('mockClient.batch — procesamiento por lotes', () => {
  it('procesa los documentos y marca el ilegible como FAILED (lote parcial)', async () => {
    await loginAs();
    const { batchId } = await call(() =>
      client.batch.upload(['solicitud-limpia.pdf', 'poder-ilegible.pdf'], IDENTITY_KEY),
    );
    await advance(12_000);
    const batch = await call(() => client.batch.status(batchId), 400);
    expect(batch.total).toBe(2);
    expect(batch.processed).toBe(2);
    expect(batch.status).toBe('COMPLETED');
    const failed = batch.items.find((item) => item.fileName.includes('ilegible'));
    expect(failed?.status).toBe('FAILED');
    expect(failed?.error).toContain('ilegible');
    const done = batch.items.find((item) => item.status === 'DONE');
    expect(done?.examId).toBeTruthy();
    expect(done?.confidence).toBeGreaterThan(0);
  });

  it('rechaza un lote vacío con VALIDATION (422)', async () => {
    await loginAs();
    await expectApiError(() => client.batch.upload([], IDENTITY_KEY), {
      code: 'VALIDATION',
      status: 422,
      message: 'al menos un documento',
    });
  });
});

/* ------------------------------ utilidades extra --------------------------- */

describe('mockClient — utilidades del contrato', () => {
  it('detail devuelve el expediente completo con signo, partes e historial', async () => {
    await loginAs();
    const detail = await call(() => client.exams.detail('exam-2025-0147'));
    expect(detail.fileNumber).toBe('2025-0147');
    expect(detail.sign.type).toBe('WORD');
    expect(detail.applicant.country).toBe('CU');
    expect(detail.history.length).toBeGreaterThan(0);
    // daysAgoIso(3) sobre el reloj fijo 2025-06-15T12:00Z (hora interna variable).
    expect(detail.filedAt.startsWith('2025-06-12T')).toBe(true);
  });

  it('detail responde NOT_FOUND para un id inexistente', async () => {
    await loginAs();
    await expectApiError(() => client.exams.detail('exam-9999'), { code: 'NOT_FOUND', status: 404 });
  });
});
