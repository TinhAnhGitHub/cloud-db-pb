import { create } from 'zustand'
import type {
  AgentPhase,
  TimelineEvent,
  TimelineEventStatus,
} from '../types/timeline'

interface TimelineState {
  phase: AgentPhase
  events: TimelineEvent[]
  startTime: number | null

  /** Begin a new agent execution */
  begin: () => void
  /** Set the current agent phase */
  setPhase: (phase: AgentPhase) => void
  /** Add or update a timeline event */
  pushEvent: (event: Omit<TimelineEvent, 'id' | 'startTime'> & { id?: string }) => void
  /** Update an existing event by id */
  updateEvent: (id: string, patch: Partial<TimelineEvent>) => void
  /** Mark a tool event as completed */
  completeEvent: (id: string, meta?: Record<string, unknown>) => void
  /** Mark execution as finished */
  finish: () => void
  /** Reset state for a new conversation turn */
  reset: () => void
}

let eventCounter = 0

export const useTimelineStore = create<TimelineState>((set) => ({
  phase: 'idle',
  events: [],
  startTime: null,

  begin() {
    set({
      phase: 'initializing',
      events: [],
      startTime: Date.now(),
    })
  },

  setPhase(phase: AgentPhase) {
    set({ phase })
  },

  pushEvent(event) {
    const id = event.id ?? `evt-${++eventCounter}`
    const now = Date.now()
    const newEvent: TimelineEvent = {
      id,
      type: event.type,
      label: event.label,
      status: event.status ?? 'running',
      toolName: event.toolName,
      toolCallId: event.toolCallId,
      detail: event.detail,
      duration: event.duration,
      meta: event.meta,
      startTime: now,
      endTime: event.endTime,
    }
    set((state) => ({ events: [...state.events, newEvent] }))
  },

  updateEvent(id, patch) {
    set((state) => ({
      events: state.events.map((e) =>
        e.id === id ? { ...e, ...patch } : e,
      ),
    }))
  },

  completeEvent(id, meta) {
    const now = Date.now()
    set((state) => ({
      events: state.events.map((e) => {
        if (e.id !== id) return e
        return {
          ...e,
          status: 'complete' as TimelineEventStatus,
          endTime: now,
          duration: now - e.startTime,
          meta: meta ? { ...e.meta, ...meta } : e.meta,
        }
      }),
    }))
  },

  finish() {
    set({
      phase: 'complete',
    })
  },

  reset() {
    set({
      phase: 'idle',
      events: [],
      startTime: null,
    })
  },
}))
