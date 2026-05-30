import { create } from 'zustand'
import type { SettingsResponse } from '../types/settings'
import { fetchSettings, updateSettings } from '../services/settingsApi'
import type { SettingsUpdateRequest } from '../types/settings'

const CACHE_KEY = 'cloud-databrick-settings'
const CACHE_TTL = 10 * 60 * 1000 // 10 minutes

interface CachedSettings {
  data: SettingsResponse
  timestamp: number
}

function loadFromStorage(): SettingsResponse | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    if (!raw) return null
    const cached: CachedSettings = JSON.parse(raw)
    if (Date.now() - cached.timestamp > CACHE_TTL) {
      localStorage.removeItem(CACHE_KEY)
      return null
    }
    return cached.data
  } catch {
    return null
  }
}

function saveToStorage(data: SettingsResponse) {
  try {
    const cached: CachedSettings = { data, timestamp: Date.now() }
    localStorage.setItem(CACHE_KEY, JSON.stringify(cached))
  } catch {
    // storage full or unavailable
  }
}

interface SettingsState {
  settings: SettingsResponse | null
  isLoading: boolean
  isStale: boolean
  error: string | null
  lastFetched: number | null

  /** Hydrate from cache then sync from server in background */
  hydrate: () => Promise<void>
  /** Force refresh from server */
  refresh: () => Promise<void>
  /** Optimistic update */
  update: (body: SettingsUpdateRequest) => Promise<void>
}

export const useSettingsStore = create<SettingsState>((set, get) => ({
  settings: null,
  isLoading: false,
  isStale: false,
  error: null,
  lastFetched: null,

  async hydrate() {
    // Layer 1: instant from localStorage
    const cached = loadFromStorage()
    if (cached) {
      set({ settings: cached, isStale: true })
    }

    // Layer 2: background sync
    try {
      set({ isLoading: !cached }) // only show loading if no cache
      const fresh = await fetchSettings()
      set({
        settings: fresh,
        isLoading: false,
        isStale: false,
        lastFetched: Date.now(),
        error: null,
      })
      saveToStorage(fresh)
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : 'Failed to load settings',
      })
    }
  },

  async refresh() {
    set({ isLoading: true, error: null })
    try {
      const fresh = await fetchSettings()
      set({
        settings: fresh,
        isLoading: false,
        isStale: false,
        lastFetched: Date.now(),
      })
      saveToStorage(fresh)
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : 'Failed to load settings',
      })
    }
  },

  async update(body) {
    const prev = get().settings

    // Optimistic update
    if (prev) {
      const optimistic = {
        ...prev,
        display_name: body.display_name ?? prev.display_name,
        email: body.email ?? prev.email,
        avatar_url: body.avatar_url ?? prev.avatar_url,
      }
      set({ settings: optimistic })
      saveToStorage(optimistic)
    }

    try {
      const updated = await updateSettings(body)
      set({ settings: updated, lastFetched: Date.now() })
      saveToStorage(updated)
    } catch (err) {
      // Rollback on failure
      if (prev) {
        set({ settings: prev })
        saveToStorage(prev)
      }
      throw err
    }
  },
}))
