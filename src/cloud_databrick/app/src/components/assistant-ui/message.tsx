import { useState, useCallback } from 'react'
import { MessagePrimitive, useMessage } from '@assistant-ui/react'
import { MarkdownTextPrimitive } from '@assistant-ui/react-markdown'
import type { CodeHeaderProps } from '@assistant-ui/react-markdown'
import remarkGfm from 'remark-gfm'
import { ThinkingIndicator } from '../chat/ThinkingIndicator'

/* ── Code block header with copy button + language badge ─── */

function CodeHeader({ language, code }: CodeHeaderProps) {
  const [copied, setCopied] = useState(false)

  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(code).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }, [code])

  return (
    <div className="code-header">
      {language && <span className="code-lang-badge">{language}</span>}
      <button type="button" className="code-copy-btn" onClick={handleCopy}>
        {copied ? '✓ Copied' : 'Copy'}
      </button>
    </div>
  )
}

const markdownComponents = {
  CodeHeader,
}

/** Shared remark plugins — remarkGfm enables tables, strikethrough, etc. */
const remarkPlugins = [remarkGfm]

/* ── Markdown renderers ────────────────────────────────────── */

function MarkdownText() {
  return (
    <MarkdownTextPrimitive
      className="markdown-body"
      components={markdownComponents}
      remarkPlugins={remarkPlugins}
    />
  )
}

/**
 * Text part rendered inside a timeline flow.
 * CSS uses :last-child to visually promote the final text to "answer" styling.
 * All earlier text parts appear as lightweight narration events.
 */
function TimelineText() {
  return (
    <div className="tl-text-part">
      <div className="tl-text-connector">
        <span className="tl-text-dot">●</span>
        <span className="tl-text-line" />
      </div>
      <div className="tl-text-body">
        <MarkdownTextPrimitive
          className="markdown-body"
          components={markdownComponents}
          remarkPlugins={remarkPlugins}
        />
      </div>
    </div>
  )
}

/* ── Tool fallback (timeline-aware) ──────────────────────── */

function ToolFallback(props: {
  toolName: string
  argsText: string
  result?: unknown
  status: { type: string }
}) {
  const { toolName, status, result } = props
  const isRunning = status.type === 'running'
  const [showResult, setShowResult] = useState(false)

  return (
    <div className="tl-event">
      <div className="tl-event-connector">
        <span className={`tl-event-dot ${isRunning ? 'tl-event-dot-pulse' : 'tl-event-dot-complete'}`}>
          {isRunning ? '⚙' : '✓'}
        </span>
        <span className="tl-event-line" />
      </div>
      <div className="tl-event-body">
        <div className="tl-tool-panel">
          {/* Tool Start Step */}
          <div className="tl-tool-step">
            <div className="tl-tool-step-icon">
              {isRunning ? (
                <span className="tl-tool-spinner" />
              ) : (
                <span className="tl-tool-step-check">✓</span>
              )}
            </div>
            <span className="tl-tool-step-label">{formatToolName(toolName)}</span>
            {isRunning && <span className="tl-event-badge">running</span>}
          </div>

          {/* Tool End Step — collapsible result dropdown */}
          {result != null && !isRunning && (
            <div className="tl-tool-step tl-tool-step-end">
              <div className="tl-tool-step-icon">
                <span className="tl-tool-step-check">📋</span>
              </div>
              <div className="tl-tool-result-dropdown">
                <button
                  type="button"
                  className="tl-tool-result-toggle"
                  onClick={() => setShowResult(!showResult)}
                >
                  <span className="tl-tool-result-chevron">{showResult ? '▾' : '▸'}</span>
                  <span>View Result</span>
                </button>
                {showResult && (
                  <div className="tl-tool-result-content">
                    <pre className="tl-event-code">
                      {typeof result === 'string' ? result : JSON.stringify(result, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

/* ── Inline tool fallback (simple messages, no timeline) ── */

function SimpleToolFallback(props: {
  toolName: string
  argsText: string
  result?: unknown
  status: { type: string }
}) {
  const { toolName, status, result } = props
  const isRunning = status.type === 'running'
  const [showResult, setShowResult] = useState(false)

  return (
    <div className={`tool-step ${isRunning ? 'tool-step-running' : 'tool-step-done'}`}>
      {/* Tool Start */}
      <div className="tool-step-header">
        {isRunning ? (
          <span className="tool-step-pulse" />
        ) : (
          <span className="tool-step-check">✓</span>
        )}
        <span className="tool-step-name">{formatToolName(toolName)}</span>
        {isRunning && <span className="tool-step-badge">running</span>}
      </div>
      {/* Tool End — collapsible result */}
      {result != null && !isRunning && (
        <div className="tool-step-result-section">
          <button type="button" className="tool-step-toggle" onClick={() => setShowResult(!showResult)}>
            {showResult ? '▾' : '▸'} View Result
          </button>
          {showResult && (
            <div className="tool-step-result-panel">
              <pre className="tool-step-code">
                {typeof result === 'string' ? result : JSON.stringify(result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

/* ── Helpers ─────────────────────────────────────────────── */

function formatToolName(name: string): string {
  return name
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}



/* ── Message components ──────────────────────────────────── */

function UserMessage() {
  return (
    <MessagePrimitive.Root className="message-root message-user">
      <div className="message-bubble message-bubble-user">
        <MessagePrimitive.Content components={{ Text: MarkdownText }} />
      </div>
    </MessagePrimitive.Root>
  )
}

/**
 * Unified assistant message.
 *
 * When tool calls are present, the entire message renders as a
 * continuous vertical execution timeline:
 *   narration → tool call → tool result → narration → ... → final answer
 *
 * The last text part is styled as the polished "final answer" via CSS
 * :last-child on .tl-text-part inside .message-timeline.
 *
 * When there are no tool calls (plain text response), it renders
 * as a simple markdown body without timeline chrome.
 */
function AssistantMessage() {
  const isRunning = useMessage((m) => m.status?.type === 'running')
  const hasToolCalls = useMessage((m) => m.content.some((p) => p.type === 'tool-call'))

  return (
    <MessagePrimitive.Root className="message-root message-assistant">
      <div className="message-avatar">
        <span>DA</span>
      </div>
      <div className={`message-body${hasToolCalls ? ' message-timeline' : ''}`}>
        {isRunning && <ThinkingIndicator />}
        <MessagePrimitive.Content
          components={{
            Text: hasToolCalls ? TimelineText : MarkdownText,
            tools: { Fallback: hasToolCalls ? ToolFallback : SimpleToolFallback },
          }}
        />
      </div>
    </MessagePrimitive.Root>
  )
}

export function Message() {
  return (
    <>
      <MessagePrimitive.If user>
        <UserMessage />
      </MessagePrimitive.If>
      <MessagePrimitive.If assistant>
        <AssistantMessage />
      </MessagePrimitive.If>
    </>
  )
}
