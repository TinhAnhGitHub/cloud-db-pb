export interface ChatHistoryItem {
  role: 'user' | 'assistant'
  content: string
}

export interface ChatRequest {
  message: string
  file_ids: string[]
  history?: ChatHistoryItem[]
  session_id?: string
}

export type ChatEventType =
  | 'message_start'
  | 'content_start'
  | 'content_delta'
  | 'content_start'
  | 'tool_call_start'
  | 'tool_call'
  | 'tool_result'
  | 'content_stop'
  | 'message_stop'
  | 'error'

export interface ChatEvent {
  event: string
  data: Record<string, unknown>
}

export interface MessageStartData {
  id: string
  role: string
}

export interface ContentDeltaData {
  text: string
}

export interface ToolCallStartData {
  name: string
  call_id: string
}

export interface ToolCallData {
  name: string
  call_id: string
  arguments: string
}

export interface ToolResultData {
  call_id: string
  output: string
}

export interface ErrorData {
  message: string
}

// ── Session-aware types ──

export interface ChatSessionSummary {
  session_id: string
  title: string
  status: 'active' | 'completed' | 'archived'
  last_message_preview: string | null
  updated_at: string | null
}

export interface ChatSessionDetail {
  session_id: string
  user_id: string
  title: string
  status: 'active' | 'completed' | 'archived'
  model_provider: string | null
  model_name: string | null
  selected_file_ids: string[]
  selected_table_paths: string[]
  created_at: string | null
  updated_at: string | null
  last_message_preview: string | null
}

export interface SessionCreateRequest {
  title?: string
  file_ids?: string[]
  table_paths?: string[]
}

export interface SessionChatRequest {
  message: string
  file_ids: string[]
}

// ── Thread projection types ──

export interface TextPart {
  type: 'text'
  text: string
}

export interface ToolCallPart {
  type: 'tool-call'
  toolCallId: string
  toolName: string
  args: Record<string, unknown>
  result?: unknown
}

export type ChatThreadPart = TextPart | ToolCallPart

export interface ChatThreadMessage {
  message_id: string
  role: 'user' | 'assistant' | 'system'
  created_at: string | null
  parts: ChatThreadPart[]
}

export interface ChatThreadResponse {
  session: ChatSessionDetail
  messages: ChatThreadMessage[]
}

export interface ChatEventResponse {
  event_id: string
  session_id: string
  turn_id: string
  turn_event_index: number
  event_type: string
  role: string | null
  content_text: string | null
  payload_json: string | null
  created_at: string | null
}

export interface ChatDeleteResponse {
  session_id: string
  deleted: boolean
}
