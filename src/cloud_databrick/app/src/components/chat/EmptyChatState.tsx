import { useChatStore } from '../../stores/chatStore'
import { useSessionStore } from '../../stores/sessionStore'

export function EmptyChatState({ onOpenPicker }: { onOpenPicker: () => void }) {
  const selectedFileIds = useChatStore((s) => s.selectedFileIds)
  const createSession = useSessionStore((s) => s.createSession)

  const handleStart = async () => {
    await createSession('New Chat', selectedFileIds.length > 0 ? selectedFileIds : undefined)
  }

  return (
    <div className="chat-empty-state">
      <div className="chat-empty-icon">
        <svg width="48" height="48" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect width="48" height="48" rx="16" fill="var(--primary-soft)" />
          <path d="M16 20h16M16 24h12M16 28h8" stroke="var(--primary)" strokeWidth="2" strokeLinecap="round" />
          <path d="M24 14l4 4-4 4" stroke="var(--primary)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      <h2 className="chat-empty-title">Data Analyst Assistant</h2>
      <p className="chat-empty-desc">
        {selectedFileIds.length > 0
          ? `${selectedFileIds.length} dataset${selectedFileIds.length > 1 ? 's' : ''} selected — start a chat to analyze your data.`
          : 'Select datasets and start a conversation to explore your data.'}
      </p>
      <div className="chat-empty-actions">
        {selectedFileIds.length === 0 && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onOpenPicker}
          >
            Choose Dataset
          </button>
        )}
        <button
          type="button"
          className="btn btn-primary"
          onClick={handleStart}
          disabled={selectedFileIds.length === 0}
        >
          Start Chat
        </button>
      </div>
      <div className="chat-empty-hints">
        <div className="chat-empty-hint">
          <span className="chat-empty-hint-icon">📊</span>
          <span>Query tables with SQL</span>
        </div>
        <div className="chat-empty-hint">
          <span className="chat-empty-hint-icon">📈</span>
          <span>Create visualizations</span>
        </div>
        <div className="chat-empty-hint">
          <span className="chat-empty-hint-icon">🔍</span>
          <span>Explore schemas & data</span>
        </div>
      </div>
    </div>
  )
}
