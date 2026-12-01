import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import {
  getCurrentUser,
  getSession,
  login as loginAPI,
  logout as logoutAPI,
  register as registerAPI,
} from '../services/api';

export const useAuthStore = create(
  persist(
    (set) => ({
      user: null,
      isAuthenticated: false,
      isLoading: true,

      login: async (username, password) => {
        await loginAPI(username, password);
        const user = await getCurrentUser();
        set({ user: user.data, isAuthenticated: true, isLoading: false });
      },

      register: async (username, password) => {
        // Registering signs the new user in.
        await registerAPI(username, password);
        const user = await getCurrentUser();
        set({ user: user.data, isAuthenticated: true, isLoading: false });
      },

      logout: async () => {
        try {
          await logoutAPI();
        } catch (e) {
          console.error('Logout failed', e);
        }
        set({ user: null, isAuthenticated: false, isLoading: false });
        localStorage.removeItem('auth-storage');
      },

      checkAuth: async () => {
        try {
          // Persisted state makes the visitor optimistically signed in until
          // the backend confirms the session.
          const user = await getSession();
          set({ user: user.data, isAuthenticated: Boolean(user.data) });
        } catch {
          set({ user: null, isAuthenticated: false });
        } finally {
          set({ isLoading: false });
        }
      }
    }),
    {
      name: 'auth-storage', // name of the item in the storage (must be unique)
      partialize: (state) => ({ 
        user: state.user, 
        isAuthenticated: state.isAuthenticated 
      }), // Only persist user and auth status, not loading state
    }
  )
);
