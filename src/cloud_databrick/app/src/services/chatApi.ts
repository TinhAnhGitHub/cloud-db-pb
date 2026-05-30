import type {
  ChatRequest,
  ChatSessionSummary,
  SessionCreateRequest,
  ChatSessionDetail,
  ChatThreadResponse,
  ChatEventResponse,
  ChatDeleteResponse,
} from '../types/chat'
import { apiRequest } from './api'
import { iterateSseEvents } from './sse'
import type { SseEvent } from './sse'

// ── Legacy (will be removed after migration) ──

export async function openChatStream(
  request: ChatRequest,
  signal?: AbortSignal,
): Promise<Response> {
  const response = await fetch('/api/chat/message', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  })

  if (!response.ok) {
    let message = `Chat request failed with status ${response.status}`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload?.detail) message = payload.detail
    } catch {
      // keep fallback
    }
    throw new Error(message)
  }

  return response
}

export async function* streamChatEvents(
  request: ChatRequest,
  signal?: AbortSignal,
): AsyncGenerator<SseEvent, void, unknown> {
  const response = await openChatStream(request, signal)
  yield* iterateSseEvents(response, signal)
}

export async function streamChat(
  request: ChatRequest,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await openChatStream(request, signal)
  await streamFromResponse(response, onEvent, signal)
}

// ── Session-aware APIs ──

export async function createSession(
  body: SessionCreateRequest,
): Promise<ChatSessionSummary> {
  return apiRequest<ChatSessionSummary>('/api/chat/sessions', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export async function listSessions(): Promise<ChatSessionSummary[]> {
  const res = await apiRequest<{ sessions: ChatSessionSummary[] }>(
    '/api/chat/sessions',
  )
  return res.sessions
}

export async function getSession(
  sessionId: string,
): Promise<ChatSessionDetail> {
  return apiRequest<ChatSessionDetail>(
    `/api/chat/sessions/${sessionId}`,
  )
}

export async function getThread(
  sessionId: string,
): Promise<ChatThreadResponse> {
  return apiRequest<ChatThreadResponse>(
    `/api/chat/sessions/${sessionId}/thread`,
  )
}

export async function getEvents(
  sessionId: string,
): Promise<ChatEventResponse[]> {
  const res = await apiRequest<{ events: ChatEventResponse[] }>(
    `/api/chat/sessions/${sessionId}/events`,
  )
  return res.events
}

export async function deleteSession(
  sessionId: string,
): Promise<ChatDeleteResponse> {
  return apiRequest<ChatDeleteResponse>(`/api/chat/sessions/${sessionId}`, {
    method: 'DELETE',
  })
}

export async function* streamSessionChat(
  sessionId: string,
  message: string,
  fileIds: string[],
  signal?: AbortSignal,
): AsyncGenerator<SseEvent, void, unknown> {
  const response = await fetch(
    `/api/chat/sessions/${sessionId}/message`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, file_ids: fileIds }),
      signal,
    },
  )

  if (!response.ok) {
    let message = `Chat request failed with status ${response.status}`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload?.detail) message = payload.detail
    } catch {
      // keep fallback
    }
    throw new Error(message)
  }

  yield* iterateSseEvents(response, signal)
}

// ── Helpers ──

async function streamFromResponse(
  response: Response,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  for await (const event of iterateSseEvents(response, signal)) {
    onEvent(event)
  }
}
