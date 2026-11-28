/**
 * Tests de los hooks de "exams" sobre TanStack Query.
 *
 * Se mockea SOLO el Adapter (`@/shared/api`): los hooks reales (queryKey,
 * staleTime, polling con refetchInterval, idempotencia) se ejecutan tal cual.
 * El polling se prueba con timers falsos (2 s por tick, igual que producción).
 */
import { QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import { act } from 'react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { useDecision, useDraft, useExams, useExam, useFeedback, useJobStatus, useResetDraft } from '@/features/exams/hooks';
import { buildDraftDictamen, buildExamDetail, buildExamSummary } from '@/test/factories';
import { buildQueryClient } from '@/test/helpers/render-with-providers';
import { ApiError } from '@/shared/api/api-error';
import type { ExamListParams, JobStatus, Paginated } from '@/shared/types';

/* --------------------------- mock del Adapter ----------------------------- */

const api = vi.hoisted(() => ({
  examsList: vi.fn<(params?: ExamListParams) => Promise<Paginated<unknown>>>(),
  examsDetail: vi.fn<(id: string) => Promise<unknown>>(),
  examsJob: vi.fn<(jobId: string) => Promise<JobStatus>>(),
  examsDecision: vi.fn<() => Promise<{ ok: boolean }>>(),
  examsFeedback: vi.fn<() => Promise<{ ok: boolean }>>(),
}));

vi.mock('@/shared/api', () => ({
  getApiClient: () => ({
    exams: {
      list: api.examsList,
      detail: api.examsDetail,
      job: api.examsJob,
      decision: api.examsDecision,
      feedback: api.examsFeedback,
    },
    dashboard: { getSummary: vi.fn() },
  }),
}));

function wrapper(): ({ children }: { children: ReactNode }) => ReactNode {
  return wrapperWith(buildQueryClient({ gcTime: 60_000 }));
}

/** Wrapper con un cliente dado (para tests que siembran caché manualmente). */
function wrapperWith(client: ReturnType<typeof buildQueryClient>): ({ children }: { children: ReactNode }) => ReactNode {
  return function TestWrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

function paginatedExams(): Paginated<ReturnType<typeof buildExamSummary>> {
  return { count: 2, next: null, previous: null, results: [buildExamSummary(), buildExamSummary({ id: 'exam-2025-0146', fileNumber: '2025-0146', aiConfidence: 62 })] };
}

beforeEach(() => {
  api.examsList.mockReset();
  api.examsDetail.mockReset();
  api.examsJob.mockReset();
  api.examsDecision.mockReset();
  api.examsFeedback.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('useExams — consulta paginada de la cola', () => {
  it('expone los resultados del servidor tras la carga', async () => {
    api.examsList.mockResolvedValue(paginatedExams());
    const { result } = renderHook(() => useExams({ status: 'IN_REVIEW' }), { wrapper: wrapper() });

    expect(result.current.isPending).toBe(true);
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.count).toBe(2);
    expect(result.current.data?.results[0]?.trademarkName).toBe('CAFÉ SIERRA MAESTRA');
    expect(api.examsList).toHaveBeenCalledWith({ status: 'IN_REVIEW' });
  });

  it('marca isError con el ApiError del contrato y permite reintentar con éxito', async () => {
    api.examsList
      .mockRejectedValueOnce(new ApiError('SERVER', 'Error interno del servidor.', 500))
      .mockResolvedValueOnce(paginatedExams());
    const { result } = renderHook(() => useExams({}), { wrapper: wrapper() });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error?.message).toBe('Error interno del servidor.');

    await act(async () => {
      await result.current.refetch();
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.examsList).toHaveBeenCalledTimes(2);
  });

  it('queda en loading inicial mientras la consulta está en vuelo', async () => {
    api.examsList.mockReturnValue(new Promise(() => undefined));
    const { result } = renderHook(() => useExams({ page: 1 }), { wrapper: wrapper() });
    expect(result.current.isPending).toBe(true);
    expect(result.current.data).toBeUndefined();
  });

  it('lanza una consulta nueva (queryKey distinta) al cambiar los filtros', async () => {
    api.examsList.mockResolvedValue(paginatedExams());
    const hooks = renderHook(
      (params: ExamListParams) => useExams(params),
      {
        initialProps: { status: 'IN_REVIEW' } as ExamListParams,
        wrapper: wrapper(),
      },
    );

    await waitFor(() => expect(hooks.result.current.isSuccess).toBe(true));
    await act(async () => {
      await hooks.rerender({ status: 'PENDING' });
    });
    await waitFor(() => {
      expect(api.examsList).toHaveBeenLastCalledWith({ status: 'PENDING' });
    });
    expect(api.examsList).toHaveBeenCalledTimes(2);
    expect(api.examsList.mock.calls.map((call) => call[0]?.status)).toEqual(['IN_REVIEW', 'PENDING']);
  });
});

describe('useExam — detalle del expediente', () => {
  it('no consulta cuando el id está vacío (enabled=false)', async () => {
    renderHook(() => useExam(''), { wrapper: wrapper() });
    expect(api.examsDetail).not.toHaveBeenCalled();
  });

  it('descarga el detalle completo para un id válido', async () => {
    const detail = buildExamDetail();
    api.examsDetail.mockResolvedValue(detail);
    const { result } = renderHook(() => useExam(detail.id), { wrapper: wrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.fileNumber).toBe('2025-0147');
    expect(result.current.data?.sign.type).toBe('WORD');
  });
});

describe('useJobStatus — polling cada 2 s hasta DONE', () => {
  const running: JobStatus = { jobId: 'job-1', status: 'RUNNING', progress: 40, stage: 'Búsqueda de interferencias', result: null, error: null };
  const done: JobStatus = { jobId: 'job-1', status: 'DONE', progress: 100, stage: 'Análisis completado', result: { examId: 'exam-2025-0147', aiConfidence: 87 }, error: null };

  it('hace polling cada 2 s y se detiene al llegar a DONE', async () => {
    vi.useFakeTimers();
    api.examsJob.mockResolvedValueOnce(running).mockResolvedValueOnce(done);
    const { result } = renderHook(() => useJobStatus('job-1'), { wrapper: wrapper() });

    // Primera carga (montaje); advanceTimersByTimeAsync agota microtareas.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(result.current.data?.status).toBe('RUNNING');
    expect(api.examsJob).toHaveBeenCalledTimes(1);

    // Tick del intervalo de 2 s → segunda consulta → DONE.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100);
    });
    expect(result.current.data?.status).toBe('DONE');

    // DONE detiene el polling: no más consultas.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6_000);
    });
    expect(api.examsJob).toHaveBeenCalledTimes(2);
  });

  it('deja de consultar al desmontar (sin fugas de intervalos)', async () => {
    vi.useFakeTimers();
    api.examsJob.mockResolvedValue(running);
    const hooks = renderHook(() => useJobStatus('job-1'), { wrapper: wrapper() });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(api.examsJob).toHaveBeenCalled();

    const callsAtUnmount = api.examsJob.mock.calls.length;
    hooks.unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(api.examsJob.mock.calls.length).toBe(callsAtUnmount);
  });
});

describe('useDecision — idempotencia en el envío', () => {
  it('envía la decisión con una clave de idempotencia UUID v4 por submit', async () => {
    api.examsDecision.mockResolvedValue({ ok: true });
    const { result } = renderHook(() => useDecision('exam-2025-0147'), { wrapper: wrapper() });

    await act(async () => {
      result.current.mutate({ decision: 'accept' });
    });
    await waitFor(() => expect(api.examsDecision).toHaveBeenCalled());

    const [examId, payload, options] = api.examsDecision.mock.calls[0] as unknown as [
      string,
      { decision: string },
      { idempotencyKey: string },
    ];
    expect(examId).toBe('exam-2025-0147');
    expect(payload.decision).toBe('accept');
    expect(options.idempotencyKey).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  });
});

describe('useDraft — borrador leído desde la caché (contrato POST/PATCH sin GET)', () => {
  it('entrega el borrador almacenado en caché por la mutación de generación', async () => {
    const client = buildQueryClient({ gcTime: 60_000 });
    const draft = buildDraftDictamen();
    client.setQueryData(['exams', 'draft', 'exam-2025-0147'], draft);
    const { result } = renderHook(() => useDraft('exam-2025-0147'), { wrapper: wrapperWith(client) });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.recommendation).toBe('APPROVE');
    expect(result.current.data?.version).toBe(1);
  });

  it('responde NOT_FOUND cuando aún no existe borrador en caché (sin reintentos)', async () => {
    const { result } = renderHook(() => useDraft('exam-2025-0146'), { wrapper: wrapper() });
    await waitFor(() => expect(result.current.isError).toBe(true));
    const error = result.current.error as ApiError;
    expect(error.code).toBe('NOT_FOUND');
    expect(error.status).toBe(404);
  });
});

describe('useFeedback — retroalimentación al pipeline de aprendizaje activo', () => {
  it('envía la retroalimentación con clave de idempotencia y notifica el éxito', async () => {
    api.examsFeedback.mockResolvedValue({ ok: true });
    const { result } = renderHook(() => useFeedback('exam-2025-0146'), { wrapper: wrapper() });

    await act(async () => {
      result.current.mutate({
        decision: 'reject',
        justification: 'La similitud fonética es concluyente.',
        aiOutput: { score: 62 },
        humanDecision: { status: 'reject' },
      });
    });
    await waitFor(() => expect(api.examsFeedback).toHaveBeenCalled());

    const [examId, payload, options] = api.examsFeedback.mock.calls[0] as unknown as [
      string,
      { decision: string },
      { idempotencyKey: string },
    ];
    expect(examId).toBe('exam-2025-0146');
    expect(payload.decision).toBe('reject');
    expect(options.idempotencyKey).toMatch(/^[0-9a-f-]{36}$/);
    expect(result.current.isSuccess).toBe(true);
  });
});

describe('useResetDraft — borrado de caché para regenerar', () => {
  it('elimina el borrador almacenado y la consulta vuelve a NOT_FOUND', async () => {
    const client = buildQueryClient({ gcTime: 60_000 });
    client.setQueryData(['exams', 'draft', 'exam-2025-0147'], buildDraftDictamen());
    const { result } = renderHook(() => {
      const reset = useResetDraft('exam-2025-0147');
      return { reset, draft: useDraft('exam-2025-0147') };
    }, { wrapper: wrapperWith(client) });

    await waitFor(() => expect(result.current.draft.isSuccess).toBe(true));

    act(() => {
      result.current.reset();
    });
    await waitFor(() => expect(client.getQueryData(['exams', 'draft', 'exam-2025-0147'])).toBeUndefined());
  });
});
