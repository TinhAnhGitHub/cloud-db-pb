import { useEffect, useRef, useState, useCallback } from 'react'
import { useSessionStore } from '../../stores/sessionStore'
import { useChatStore } from '../../stores/chatStore'
import { SessionItem } from './SessionItem'
import { MessageSquarePlus, Search, Loader2 } from 'lucide-react'

export function SessionSidebar() {
  const sessions = useSessionStore((s) => s.sessions)
  const sessionsLoading = useSessionStore((s) => s.sessionsLoading)
  const sessionsError = useSessionStore((s) => s.sessionsError)
  const activeSessionId = useSessionStore((s) => s.activeSessionId)
  const deletingSessionIds = useSessionStore((s) => s.deletingSessionIds)
  const fetchSessions = useSessionStore((s) => s.fetchSessions)
  const createSession = useSessionStore((s) => s.createSession)
  const selectSession = useSessionStore((s) => s.selectSession)
  const deleteSession = useSessionStore((s) => s.deleteSession)

  const selectedFileIds = useChatStore((s) => s.selectedFileIds)

  const [search, setSearch] = useState('')
  const [isCreating, setIsCreating] = useState(false)

  // Fetch sessions only once on mount — stable ref avoids re-triggering
  const hasFetchedRef = useRef(false)
  useEffect(() => {
    if (hasFetchedRef.current) return
    hasFetchedRef.current = true
    void fetchSessions()
  }, [fetchSessions])

  const filteredSessions = sessions.filter((s) => {
    if (!search) return true
    const q = search.toLowerCase()
    return (
      s.title.toLowerCase().includes(q) ||
      (s.last_message_preview ?? '').toLowerCase().includes(q)
    )
  })

  const handleNewChat = useCallback(async () => {
    if (isCreating) return
    setIsCreating(true)
    try {
      await createSession(
        'New Chat',
        selectedFileIds.length > 0 ? selectedFileIds : undefined,
      )
    } catch (err) {
      console.error('Failed to create session:', err)
    } finally {
      setIsCreating(false)
    }
  }, [createSession, selectedFileIds, isCreating])

  const handleSelect = useCallback(
    (sessionId: string) => {
      void selectSession(sessionId)
    },
    [selectSession],
  )

  const handleDelete = useCallback(
    (sessionId: string) => {
      void deleteSession(sessionId)
    },
    [deleteSession],
  )

  return (
    <aside className="session-sidebar">
      <div className="session-sidebar-header">
        <h2 className="session-sidebar-title">Chats</h2>
        <button
          type="button"
          className="session-new-btn"
          onClick={handleNewChat}
          disabled={isCreating}
          title="New chat"
        >
          {isCreating ? (
            <Loader2 size={18} className="spin" />
          ) : (
            <MessageSquarePlus size={18} />
          )}
        </button>
      </div>

      <div className="session-search">
        <Search size={14} className="session-search-icon" />
        <input
          type="text"
          className="session-search-input"
          placeholder="Search chats..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <div className="session-list">
        {sessionsLoading && sessions.length === 0 && (
          <div className="session-list-loading">
            <Loader2 size={20} className="spin" />
            <span>Loading chats...</span>
          </div>
        )}

        {sessionsError && (
          <div className="session-list-error">
            Failed to load chats
          </div>
        )}

        {!sessionsLoading && filteredSessions.length === 0 && (
          <div className="session-list-empty">
            {search ? 'No matching chats' : 'No chats yet'}
          </div>
        )}

        {filteredSessions.map((s) => (
          <SessionItem
            key={s.session_id}
            sessionId={s.session_id}
            title={s.title}
            status={s.status}
            lastMessagePreview={s.last_message_preview}
            updatedAt={s.updated_at}
            isActive={s.session_id === activeSessionId}
            isDeleting={deletingSessionIds.has(s.session_id)}
            onSelect={() => handleSelect(s.session_id)}
            onDelete={() => handleDelete(s.session_id)}
          />
        ))}
      </div>
    </aside>
  )
}
