import { create } from 'zustand'

import { getCurrentUser } from '../services/authApi'
import type { CurrentUser } from '../types/auth'

interface AuthState {
  user: CurrentUser | null
  isLoading: boolean
  isBootstrapped: boolean
  error: string | null
  bootstrap: () => Promise<void>
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  isLoading: false,
  isBootstrapped: false,
  error: null,
  async bootstrap() {
    if (get().isLoading || get().isBootstrapped) {
      return
    }

    set({ isLoading: true, error: null })
    try {
      const user = await getCurrentUser()
      set({ user, isLoading: false, isBootstrapped: true })
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Failed to load profile'
      set({
        user: null,
        isLoading: false,
        isBootstrapped: true,
        error: message,
      })
    }
  },
}))
