import { ThreadPrimitive, ComposerPrimitive } from '@assistant-ui/react'
import { Message } from './message'

export function Thread() {
  return (
    <ThreadPrimitive.Root className="thread-root">
      <ThreadPrimitive.Viewport className="thread-viewport">
        <ThreadPrimitive.Empty>
          <div className="thread-empty">
            <div className="thread-empty-icon">
              <span>DA</span>
            </div>
            <h2 className="thread-empty-title">Data Analyst Assistant</h2>
            <p className="thread-empty-desc">
              Upload your CSV files, then ask questions about your data.
            </p>
            <p className="thread-empty-hint">
              I can query tables, analyze data, and create visualizations.
            </p>
          </div>
        </ThreadPrimitive.Empty>
        <ThreadPrimitive.Messages components={{ Message }} />
      </ThreadPrimitive.Viewport>
      <div className="thread-composer-wrapper">
        <ComposerPrimitive.Root className="composer-root">
          <ComposerPrimitive.Input
            placeholder="Ask about your data..."
            className="composer-input"
            autoFocus
          />
          <div className="composer-actions">
            <ComposerPrimitive.Cancel className="composer-cancel">
              Stop
            </ComposerPrimitive.Cancel>
            <ComposerPrimitive.Send className="composer-send">
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M3 8L13 8M13 8L9 4M13 8L9 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
              Send
            </ComposerPrimitive.Send>
          </div>
        </ComposerPrimitive.Root>
      </div>
    </ThreadPrimitive.Root>
  )
}
