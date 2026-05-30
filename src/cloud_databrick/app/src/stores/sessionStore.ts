import { create } from 'zustand'
import type {
  ChatSessionSummary,
  ChatSessionDetail,
  ChatThreadMessage,
} from '../types/chat'
import {
  createSession as apiCreateSession,
  listSessions as apiListSessions,
  getSession as apiGetSession,
  getThread as apiGetThread,
  deleteSession as apiDeleteSession,
} from '../services/chatApi'

interface SessionState {
  // ── Session list ──
  sessions: ChatSessionSummary[]
  sessionsLoading: boolean
  sessionsError: string | null

  // ── Active session ──
  activeSessionId: string | null
  activeSession: ChatSessionDetail | null
  thread: ChatThreadMessage[]
  threadLoading: boolean
  threadError: string | null

  // ── Deleting ──
  deletingSessionIds: Set<string>

  // ── Actions ──
  fetchSessions: () => Promise<void>
  createSession: (
    title: string,
    fileIds?: string[],
    tablePaths?: string[],
  ) => Promise<ChatSessionSummary>
  selectSession: (sessionId: string) => Promise<void>
  deleteSession: (sessionId: string) => Promise<void>
  clearActiveSession: () => void
  refreshThread: () => Promise<void>
}

export const useSessionStore = create<SessionState>((set, get) => ({
  sessions: [],
  sessionsLoading: false,
  sessionsError: null,

  activeSessionId: null,
  activeSession: null,
  thread: [],
  threadLoading: false,
  threadError: null,

  deletingSessionIds: new Set<string>(),

  async fetchSessions() {
    set({ sessionsLoading: true, sessionsError: null })
    try {
      const sessions = await apiListSessions()
      const sorted = [...sessions].sort((a, b) => {
        const ta = a.updated_at ? new Date(a.updated_at).getTime() : 0
        const tb = b.updated_at ? new Date(b.updated_at).getTime() : 0
        return tb - ta
      })
      set({ sessions: sorted, sessionsLoading: false })
    } catch (err) {
      set({
        sessionsError: err instanceof Error ? err.message : 'Failed to load sessions',
        sessionsLoading: false,
      })
    }
  },

  async createSession(title, fileIds, tablePaths) {
    const session = await apiCreateSession({
      title,
      file_ids: fileIds,
      table_paths: tablePaths,
    })
    set((state) => ({
      sessions: [session, ...state.sessions],
      activeSessionId: session.session_id,
      activeSession: null,
      thread: [],
      threadError: null,
      threadLoading: true,
    }))
    try {
      const [sessionDetail, threadResp] = await Promise.all([
        apiGetSession(session.session_id),
        apiGetThread(session.session_id),
      ])
      set({
        activeSession: sessionDetail,
        thread: threadResp.messages,
        threadLoading: false,
      })
    } catch {
      set({ threadLoading: false })
    }
    return session
  },

  async selectSession(sessionId) {
    const { activeSessionId, threadLoading } = get()

    // Skip if already on this session or already loading it
    if (sessionId === activeSessionId) return
    if (threadLoading && activeSessionId === sessionId) return

    set({
      activeSessionId: sessionId,
      thread: [],
      threadLoading: true,
      threadError: null,
    })
    try {
      const [sessionDetail, threadResp] = await Promise.all([
        apiGetSession(sessionId),
        apiGetThread(sessionId),
      ])
      // Only apply if this session is still the active one (handles rapid switching)
      if (get().activeSessionId !== sessionId) return
      set({
        activeSession: sessionDetail,
        thread: threadResp.messages,
        threadLoading: false,
      })
    } catch (err) {
      // Only apply error if this session is still the active one
      if (get().activeSessionId !== sessionId) return
      set({
        threadError: err instanceof Error ? err.message : 'Failed to load session',
        threadLoading: false,
      })
    }
  },

async deleteSession(sessionId) {
    set((state) => {
      const next = new Set(state.deletingSessionIds)
      next.add(sessionId)
      return { deletingSessionIds: next }
    })
    try {
      await apiDeleteSession(sessionId)
      set((state) => {
        const nextDeleting = new Set(state.deletingSessionIds)
        nextDeleting.delete(sessionId)
        const nextSessions = state.sessions.filter(
          (s) => s.session_id !== sessionId,
        )
        const wasActive = state.activeSessionId === sessionId
        return {
          sessions: nextSessions,
          deletingSessionIds: nextDeleting,
          ...(wasActive
            ? {
                activeSessionId: null,
                activeSession: null,
                thread: [],
                threadError: null,
              }
            : {}),
        }
      })
    } catch {
      set((state) => {
        const next = new Set(state.deletingSessionIds)
        next.delete(sessionId)
        return { deletingSessionIds: next }
      })
    }
  },

  clearActiveSession() {
    set({
      activeSessionId: null,
      activeSession: null,
      thread: [],
      threadError: null,
    })
  },

  async refreshThread() {
    const { activeSessionId } = get()
    if (!activeSessionId) return
    set({ threadLoading: true, threadError: null })
    try {
      const [sessionDetail, threadResp] = await Promise.all([
        apiGetSession(activeSessionId),
        apiGetThread(activeSessionId),
      ])
      // Only apply if session hasn't changed during the fetch
      if (get().activeSessionId !== activeSessionId) return
      set({
        activeSession: sessionDetail,
        thread: threadResp.messages,
        threadLoading: false,
      })
    } catch (err) {
      if (get().activeSessionId !== activeSessionId) return
      set({
        threadError: err instanceof Error ? err.message : 'Failed to refresh thread',
        threadLoading: false,
      })
    }
  },
}))
