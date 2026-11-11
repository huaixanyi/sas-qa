import { computed, ref } from 'vue';
import { defineStore } from 'pinia';
import { api } from '../api';
import type { AuthenticatedUser } from '../types';

type AuthStatus = 'unknown' | 'authenticated' | 'anonymous';

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AuthenticatedUser | null>(null);
  const status = ref<AuthStatus>('unknown');
  const isAuthenticated = computed(() => status.value === 'authenticated' && user.value !== null);
  let sessionRequest: Promise<boolean> | null = null;

  const refreshSession = async (): Promise<boolean> => {
    if (sessionRequest) return sessionRequest;
    sessionRequest = (async () => {
      try {
        const session = await api.getCurrentSession();
        user.value = { id: session.id, username: session.username };
        api.setCsrfToken(session.csrfToken);
        status.value = 'authenticated';
        return true;
      } catch {
        user.value = null;
        api.setCsrfToken(null);
        status.value = 'anonymous';
        return false;
      } finally {
        sessionRequest = null;
      }
    })();
    return sessionRequest;
  };

  const login = async (username: string, password: string): Promise<void> => {
    const result = await api.login(username, password);
    user.value = result.user;
    api.setCsrfToken(result.csrfToken);
    status.value = 'authenticated';
  };

  const logout = async (): Promise<void> => {
    try {
      await api.logout();
    } finally {
      user.value = null;
      api.setCsrfToken(null);
      status.value = 'anonymous';
    }
  };

  return { user, status, isAuthenticated, refreshSession, login, logout };
});
