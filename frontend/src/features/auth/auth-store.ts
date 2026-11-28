'use client';

/**
 * Estado global de autenticación (Zustand).
 * El JWT vive SOLO en memoria (no en localStorage) por seguridad; al recargar
 * la pestaña la sesión se cierra y se solicita login de nuevo.
 */
import { create } from 'zustand';
import type { User } from '@/shared/types';
import { clearTokens, setTokens } from '@/shared/api/token-store';

interface AuthState {
  user: User | null;
  status: 'unknown' | 'authenticated' | 'unauthenticated';
  setSession: (user: User, access: string, refresh?: string) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  status: 'unknown',
  setSession: (user, access, refresh) => {
    setTokens(access, refresh);
    set({ user, status: 'authenticated' });
  },
  clearSession: () => {
    clearTokens();
    set({ user: null, status: 'unauthenticated' });
  },
}));
