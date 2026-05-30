/** Agent execution timeline event types */

export type TimelineEventType =
  | 'thinking'
  | 'tool-call'
  | 'tool-result'
  | 'success'
  | 'warning'
  | 'error'

export type TimelineEventStatus = 'pending' | 'running' | 'complete' | 'error'

export interface TimelineEvent {
  id: string
  type: TimelineEventType
  label: string
  status: TimelineEventStatus
  toolName?: string
  toolCallId?: string
  detail?: string
  duration?: number
  meta?: Record<string, unknown>
  startTime: number
  endTime?: number
}

export type AgentPhase =
  | 'idle'
  | 'initializing'
  | 'thinking'
  | 'using-tool'
  | 'processing'
  | 'finalizing'
  | 'complete'
  | 'error'

export interface AgentExecutionState {
  phase: AgentPhase
  events: TimelineEvent[]
  startTime: number | null
  totalDuration: number | null
}
