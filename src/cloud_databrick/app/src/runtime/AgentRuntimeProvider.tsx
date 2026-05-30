import { useEffect, useMemo } from 'react'
import { AssistantRuntimeProvider, useLocalRuntime } from '@assistant-ui/react'
import type { ThreadMessageLike } from '@assistant-ui/react'
import type { ChatThreadMessage } from '../types/chat'

import { DatabricksAgentAdapter } from './DatabricksAgentAdapter'
import { useChatStore } from '../stores/chatStore'
import { useSessionStore } from '../stores/sessionStore'

interface AgentRuntimeProviderProps {
  fileIds: string[]
  children: React.ReactNode
}

function convertThreadMessages(messages: ChatThreadMessage[]): ThreadMessageLike[] {
  return messages
    .filter((m) => m.role !== 'system')
    .map((m) => {
      const content: ThreadMessageLike['content'] =
        m.parts.length === 0
          ? [{ type: 'text', text: '' }]
          : m.parts.map((part) => {
              if (part.type === 'text') {
                return { type: 'text', text: part.text }
              }
              return {
                type: 'tool-call',
                toolCallId: part.toolCallId,
                toolName: part.toolName,
                args: part.args as Record<string, never>,
                argsText: JSON.stringify(part.args),
                result: part.result,
              } as Extract<ThreadMessageLike['content'], readonly unknown[]>[number]
            })

      return {
        id: m.message_id,
        role: m.role === 'user' ? 'user' : 'assistant',
        content,
        createdAt: m.created_at ? new Date(m.created_at) : new Date(),
        status: m.role === 'user' ? undefined : 'complete',
      } as ThreadMessageLike
    })
}

export function AgentRuntimeProvider({ fileIds, children }: AgentRuntimeProviderProps) {
  const setSelectedFileIds = useChatStore((s) => s.setSelectedFileIds)
  useEffect(() => { setSelectedFileIds(fileIds) }, [fileIds, setSelectedFileIds])

  const thread = useSessionStore((s) => s.thread)
  const initialMessages = useMemo(() => convertThreadMessages(thread), [thread])

  const runtime = useLocalRuntime(DatabricksAgentAdapter, {
    initialMessages,
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      {children}
    </AssistantRuntimeProvider>
  )
}
