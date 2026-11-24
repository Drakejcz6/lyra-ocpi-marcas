/**
 * Singleton de TanStack Query compartido por toda la app.
 * Permite invalidar caché desde hooks/fuera de componentes sin colisión de instancias.
 */
import { QueryClient } from '@tanstack/react-query';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
    mutations: {
      onError: (error) => {
        // Manejo centralizado de errores de mutación con toast.
        import('sonner').then(({ toast }) => {
          import('@/shared/api/api-error').then(({ normalizeError }) => {
            toast.error(normalizeError(error).message);
          });
        });
      },
    },
  },
});
