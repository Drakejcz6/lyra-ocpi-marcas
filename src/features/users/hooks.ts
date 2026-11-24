'use client';

/** Hooks del dominio de usuarios (solo Administrador). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { getApiClient } from '@/shared/api';
import { queryKeys } from '@/shared/api/query-keys';
import { normalizeError } from '@/shared/api/api-error';
import type { CreateUserPayload, UpdateUserPayload } from '@/shared/types';

export function useUsers(search: string) {
  return useQuery({
    queryKey: queryKeys.users.list({ search }),
    queryFn: () => getApiClient().users.list({ search }),
    placeholderData: (previous) => previous,
  });
}

export function useCreateUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CreateUserPayload) => getApiClient().users.create(payload),
    onSuccess: (user) => {
      toast.success(`Usuario ${user.username} creado correctamente.`);
      void queryClient.invalidateQueries({ queryKey: queryKeys.users.list() });
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.auditLogs() });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useUpdateUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UpdateUserPayload) => getApiClient().users.update(payload.id, payload),
    onSuccess: (user) => {
      toast.success(`Usuario ${user.username} actualizado.`);
      void queryClient.invalidateQueries({ queryKey: queryKeys.users.list() });
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.auditLogs() });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}

export function useDeleteUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => getApiClient().users.remove(id),
    onSuccess: () => {
      toast.success('Usuario eliminado.');
      void queryClient.invalidateQueries({ queryKey: queryKeys.users.list() });
      void queryClient.invalidateQueries({ queryKey: queryKeys.admin.auditLogs() });
    },
    onError: (error) => toast.error(normalizeError(error).message),
  });
}
