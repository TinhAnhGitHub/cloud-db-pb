import { formatRelativeTime } from '../../utils/time'
import { Trash2, Loader2 } from 'lucide-react'

interface SessionItemProps {
  sessionId: string
  title: string
  status: string
  lastMessagePreview: string | null
  updatedAt: string | null
  isActive: boolean
  isDeleting: boolean
  onSelect: () => void
  onDelete: () => void
}

export function SessionItem({
  title,
  status,
  lastMessagePreview,
  updatedAt,
  isActive,
  isDeleting,
  onSelect,
  onDelete,
}: SessionItemProps) {
  return (
    <div
      className={`session-item ${isActive ? 'session-item-active' : ''} session-item-${status}${isDeleting ? ' session-item-deleting' : ''}`}
      title={title}
    >
      <button
        type="button"
        className="session-item-content"
        onClick={onSelect}
        disabled={isDeleting}
      >
        <div className="session-item-header">
          <span className="session-item-title">
            {title || 'Untitled'}
          </span>
          <span className="session-item-time">
            {formatRelativeTime(updatedAt)}
          </span>
        </div>
        {lastMessagePreview && (
          <span className="session-item-preview">
            {lastMessagePreview.length > 80
              ? lastMessagePreview.slice(0, 80) + '...'
              : lastMessagePreview}
          </span>
        )}
      </button>
      <button
        type="button"
        className="session-item-delete"
        onClick={(e) => {
          e.stopPropagation()
          if (!isDeleting) onDelete()
        }}
        disabled={isDeleting}
        title="Delete chat"
        aria-label="Delete chat"
      >
        {isDeleting ? (
          <Loader2 size={14} className="spin" />
        ) : (
          <Trash2 size={14} />
        )}
      </button>
    </div>
  )
}
