const MINUTE = 60
const HOUR = 3600
const DAY = 86400
const WEEK = 604800

export function formatRelativeTime(dateStr: string | null | undefined): string {
  if (!dateStr) return ''

  const date = new Date(dateStr)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffSec = Math.floor(diffMs / 1000)

  if (diffSec < 0) return 'just now'
  if (diffSec < MINUTE) return 'just now'
  if (diffSec < HOUR) {
    const m = Math.floor(diffSec / MINUTE)
    return `${m}m ago`
  }
  if (diffSec < DAY) {
    const h = Math.floor(diffSec / HOUR)
    return `${h}h ago`
  }
  if (diffSec < WEEK) {
    const d = Math.floor(diffSec / DAY)
    return `${d}d ago`
  }

  return date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
  })
}

export function formatShortDate(dateStr: string | null | undefined): string {
  if (!dateStr) return ''
  return new Date(dateStr).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}
