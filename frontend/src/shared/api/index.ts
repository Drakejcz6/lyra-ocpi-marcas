/**
 * Fábrica del Adapter de API.
 * Cambia entre HttpApiClient (Django) y MockApiClient según NEXT_PUBLIC_USE_MOCKS,
 * sin que los componentes conozcan la implementación.
 */
import type { ApiClient } from '@/shared/api/api-client';
import { env } from '@/shared/config/env';
import { createHttpApiClient } from '@/shared/api/http-client';
import { mockClient } from '@/shared/api/mock-client';

let instance: ApiClient | null = null;

export function getApiClient(): ApiClient {
  if (!instance) {
    instance = env.useMocks ? mockClient : createHttpApiClient();
  }
  return instance;
}
