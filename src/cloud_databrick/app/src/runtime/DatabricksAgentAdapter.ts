import type { ChatModelAdapter, ChatModelRunOptions, ChatModelRunResult } from '@assistant-ui/react'

import { streamSessionChat } from '../services/chatApi'
import type { SseEvent } from '../services/sse'
import { useSessionStore } from '../stores/sessionStore'
import { useChatStore } from '../stores/chatStore'
import { useTimelineStore } from '../stores/timelineStore'

function formatToolLabel(name: string): string {
  return name.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

type JsonPrimitive = string | number | boolean | null
type JsonValue = JsonPrimitive | JsonObject | JsonValue[]
type JsonObject = { [key: string]: JsonValue }

type ContentPart =
  | { type: 'text'; text: string }
  | {
      type: 'tool-call'
      toolCallId: string
      toolName: string
      args: JsonObject
      argsText: string
      result?: unknown
    }

function isJsonObject(value: unknown): value is JsonObject {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function buildContent(parts: ContentPart[]): ContentPart[] {
  if (parts.length === 0) {
    return [{ type: 'text', text: '' }]
  }
  return parts
}

export const DatabricksAgentAdapter: ChatModelAdapter = {
  async *run({ messages, abortSignal }: ChatModelRunOptions): AsyncGenerator<ChatModelRunResult, void> {
    const sessionId = useSessionStore.getState().activeSessionId
    const selectedFileIds = useChatStore.getState().selectedFileIds
    const timeline = useTimelineStore.getState()
    timeline.begin()

    if (!sessionId) {
      timeline.finish()
      yield {
        content: [{ type: 'text' as const, text: 'No active session. Please create or select a chat session.' }],
        status: { type: 'complete' as const, reason: 'unknown' as const },
      }
      return
    }

    const lastUserMessage = messages[messages.length - 1]
    const userText = lastUserMessage?.content
      .filter((p) => p.type === 'text')
      .map((p) => (p as { type: 'text'; text: string }).text)
      .join('\n') ?? ''

    // Ordered content parts — keeps text and tool calls in stream order
    const parts: ContentPart[] = []
    let currentTextIdx = -1
    const toolCallMap = new Map<string, number>()
    let streamCompleted = false

    // Initial yield to show "thinking" state
    timeline.setPhase('thinking')
    timeline.pushEvent({
      id: 'thinking-0',
      type: 'thinking',
      label: 'Analyzing request...',
      status: 'running',
    })
    yield {
      content: [{ type: 'text' as const, text: '' }],
      status: { type: 'running' as const },
    }

    function ensureTextPart(): number {
      if (currentTextIdx === -1 || parts[currentTextIdx].type !== 'text') {
        parts.push({ type: 'text', text: '' })
        currentTextIdx = parts.length - 1
      }
      return currentTextIdx
    }

    for await (const event of streamSessionChat(sessionId, userText, selectedFileIds, abortSignal)) {
      const { event: eventName, data } = event as SseEvent
      const d = data as Record<string, unknown>
      let shouldYield = false

      if (eventName === 'content_delta') {
        const text = (d.text as string) ?? ''
        if (text.length > 0) {
          timeline.completeEvent('thinking-0')
          timeline.setPhase('processing')
          const idx = ensureTextPart()
          const current = parts[idx] as { type: 'text'; text: string }
          if (text.length > current.text.length && text.startsWith(current.text)) {
            current.text = text
          } else if (!current.text.endsWith(text)) {
            current.text += text
          }
          shouldYield = true
        }
      } else if (eventName === 'tool_call_start') {
        const callId = (d.call_id as string) ?? ''
        const toolName = (d.name as string) ?? ''
        if (callId) {
          timeline.setPhase('using-tool')
          timeline.completeEvent('thinking-0')
          timeline.pushEvent({
            id: `tool-${callId}`,
            type: 'tool-call',
            label: `Running ${formatToolLabel(toolName)}`,
            status: 'running',
            toolName,
            toolCallId: callId,
          })
          currentTextIdx = -1
          const toolPart: ContentPart = {
            type: 'tool-call',
            toolCallId: callId,
            toolName,
            args: {},
            argsText: '',
          }
          parts.push(toolPart)
          toolCallMap.set(callId, parts.length - 1)
          shouldYield = true
        }
      } else if (eventName === 'tool_call') {
        const callId = (d.call_id as string) ?? ''
        let idx = toolCallMap.get(callId)
        if (idx === undefined && callId) {
          currentTextIdx = -1
          const toolPart: ContentPart = {
            type: 'tool-call',
            toolCallId: callId,
            toolName: (d.name as string) ?? '',
            args: {},
            argsText: '',
          }
          parts.push(toolPart)
          idx = parts.length - 1
          toolCallMap.set(callId, idx)
        }
        if (idx !== undefined) {
          const tc = parts[idx] as ContentPart & { type: 'tool-call' }
          tc.argsText = (d.arguments as string) ?? '{}'
          try {
            const parsed = JSON.parse(tc.argsText) as unknown
            tc.args = isJsonObject(parsed) ? parsed : {}
          } catch {
            tc.args = {}
          }
          shouldYield = true
        }
      } else if (eventName === 'tool_result') {
        const callId = (d.call_id as string) ?? ''
        let idx = toolCallMap.get(callId)
        if (idx === undefined && callId) {
          currentTextIdx = -1
          const toolPart: ContentPart = {
            type: 'tool-call',
            toolCallId: callId,
            toolName: '',
            args: {},
            argsText: '',
          }
          parts.push(toolPart)
          idx = parts.length - 1
          toolCallMap.set(callId, idx)
        }
        if (idx !== undefined) {
          const tc = parts[idx] as ContentPart & { type: 'tool-call' }
          let parsedResult: unknown
          try {
            parsedResult = JSON.parse((d.output as string) ?? '{}')
          } catch {
            parsedResult = d.output
          }
          tc.result = parsedResult

          const meta: Record<string, unknown> = {}
          if (typeof parsedResult === 'object' && parsedResult !== null) {
            const r = parsedResult as Record<string, unknown>
            if (r.row_count != null) meta.rows = r.row_count
            if (r.error) meta.error = String(r.error)
            if (r.columns && Array.isArray(r.columns)) meta.columns = (r.columns as unknown[]).length
          }
          timeline.completeEvent(`tool-${callId}`, meta)
          timeline.setPhase('processing')

          currentTextIdx = -1
          shouldYield = true
        }
      } else if (eventName === 'message_stop') {
        streamCompleted = true
        timeline.setPhase('finalizing')
      } else if (eventName === 'error') {
        timeline.setPhase('error')
        timeline.pushEvent({
          type: 'error',
          label: (d.message as string) ?? 'Chat error',
          status: 'error',
        })
        throw new Error((d.message as string) ?? 'Chat error from server')
      }

      if (shouldYield) {
        yield {
          content: buildContent(parts),
          status: { type: 'running' as const },
        }
      }
    }

    timeline.finish()

    yield {
      content: buildContent(parts.length > 0 ? parts : [{ type: 'text', text: 'No response received.' }]),
      status: {
        type: 'complete' as const,
        reason: streamCompleted ? ('stop' as const) : ('unknown' as const),
      },
    }
  },
}
