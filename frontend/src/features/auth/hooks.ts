'use client';

/**
 * Hooks de autenticación sobre TanStack Query.
 */
import { useMutation, useQuery } from '@tanstack/react-query';
import { toast } from 'sonner';
import { getApiClient } from '@/shared/api';
import { queryKeys } from '@/shared/api/query-keys';
import { normalizeError } from '@/shared/api/api-error';
import type { LoginPayload, User } from '@/shared/types';
import { useAuthStore } from '@/features/auth/auth-store';
import { navigate } from '@/app/router/router';
import { ROLE_LABELS } from '@/shared/lib/rbac';

/** login + establecimiento de sesión. */
export function useLogin() {
  const setSession = useAuthStore((s) => s.setSession);
  return useMutation({
    mutationFn: async (payload: LoginPayload): Promise<User> => {
      const client = getApiClient();
      const response = await client.auth.login(payload);
      setSession(response.user, response.access, response.refresh);
      return response.user;
    },
    onSuccess: (user) => {
      toast.success(`Bienvenido(a), ${user.firstName}. ${ROLE_LABELS[user.role]}`);
      // Redirección por rol: el administrador aterriza en monitoreo.
      if (user.role === 'ADMIN') {
        navigate('/admin/monitoring');
      } else {
        navigate('/');
      }
    },
    onError: (error) => {
      toast.error(normalizeError(error).message);
    },
  });
}

/** logout + limpieza de sesión. */
export function useLogout() {
  const clearSession = useAuthStore((s) => s.clearSession);
  return useMutation({
    mutationFn: async () => {
      try {
        await getApiClient().auth.logout();
      } finally {
        clearSession();
      }
    },
    onSuccess: () => {
      toast.info('Sesión cerrada correctamente.');
      navigate('/login');
    },
    onError: () => {
      // incluso si el backend falla, la sesión local se limpia
      clearSession();
      navigate('/login');
    },
  });
}

/** Usuario autenticado (para restaurar sesión o validar token). */
export function useMe(enabled = true) {
  const setSession = useAuthStore((s) => s.setSession);
  const clearSession = useAuthStore((s) => s.clearSession);
  return useQuery({
    queryKey: queryKeys.auth.me,
    queryFn: async () => {
      try {
        const user = await getApiClient().auth.me();
        return user;
      } catch (error) {
        clearSession();
        throw error;
      }
    },
    enabled,
    retry: false,
    staleTime: 60_000,
  });
}
