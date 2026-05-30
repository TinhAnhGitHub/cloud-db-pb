import { useState, useMemo } from 'react'
import { useTimelineStore } from '../../stores/timelineStore'
import type { TimelineEvent, AgentPhase } from '../../types/timeline'

const phaseLabels: Record<AgentPhase, string> = {
  idle: '',
  initializing: 'Initializing...',
  thinking: 'Thinking through your request...',
  'using-tool': 'Using tools...',
  processing: 'Processing results...',
  finalizing: 'Preparing answer...',
  complete: 'Complete',
  error: 'An error occurred',
}

const eventIcons: Record<TimelineEvent['type'], string> = {
  thinking: '◐',
  'tool-call': '⚙',
  'tool-result': '✓',
  success: '✓',
  warning: '⚠',
  error: '✕',
}

const eventColors: Record<TimelineEvent['type'], string> = {
  thinking: 'neutral',
  'tool-call': 'blue',
  'tool-result': 'green',
  success: 'green',
  warning: 'amber',
  error: 'red',
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

function TimelineNode({ event, isLast }: { event: TimelineEvent; isLast: boolean }) {
  const [expanded, setExpanded] = useState(false)
  const isRunning = event.status === 'running' || event.status === 'pending'
  const color = eventColors[event.type]

  return (
    <div className={`tl-node tl-${color} ${isRunning ? 'tl-node-active' : ''}`}>
      <div className="tl-connector">
        <span className={`tl-dot ${isRunning ? 'tl-dot-pulse' : ''}`}>
          {eventIcons[event.type]}
        </span>
        {!isLast && <span className="tl-line" />}
      </div>
      <div className="tl-body">
        <button
          type="button"
          className="tl-header"
          onClick={() => setExpanded(!expanded)}
          aria-expanded={expanded}
        >
          <span className="tl-label">{event.label}</span>
          {event.duration != null && (
            <span className="tl-duration">{formatDuration(event.duration)}</span>
          )}
          {isRunning && <span className="tl-running-badge">running</span>}
        </button>
        {expanded && event.detail && (
          <div className="tl-detail">{event.detail}</div>
        )}
        {expanded && event.meta && Object.keys(event.meta).length > 0 && (
          <div className="tl-meta">
            {Object.entries(event.meta).map(([k, v]) => (
              <span key={k} className="tl-meta-item">
                <span className="tl-meta-key">{k}:</span>{' '}
                <span className="tl-meta-val">{String(v)}</span>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export function ExecutionTimeline() {
  const phase = useTimelineStore((s) => s.phase)
  const events = useTimelineStore((s) => s.events)
  const startTime = useTimelineStore((s) => s.startTime)
  const [expanded, setExpanded] = useState(false)

  const totalDuration = useMemo(() => {
    if (!startTime) return null
    if (phase === 'complete') {
      const lastEvent = events[events.length - 1]
      return (lastEvent?.endTime ?? Date.now()) - startTime
    }
    return null
  }, [startTime, phase, events])

  if (phase === 'idle' || events.length === 0) return null

  const isComplete = phase === 'complete'

  return (
    <div className="execution-timeline">
      {/* Collapsed summary */}
      <button
        type="button"
        className={`tl-summary ${expanded ? 'tl-summary-expanded' : ''}`}
        onClick={() => setExpanded(!expanded)}
      >
        <span className="tl-summary-indicator">
          {isComplete ? (
            <span className="tl-summary-dot tl-summary-complete">✓</span>
          ) : (
            <span className="tl-summary-dot tl-summary-active" />
          )}
        </span>
        <span className="tl-summary-text">
          {isComplete
            ? `Completed in ${totalDuration ? formatDuration(totalDuration) : '—'}`
            : phaseLabels[phase]}
        </span>
        <span className="tl-summary-count">
          {events.length} step{events.length !== 1 ? 's' : ''}
        </span>
        <span className="tl-expand-icon">{expanded ? '▾' : '▸'}</span>
      </button>

      {/* Expanded timeline */}
      {expanded && (
        <div className="tl-events">
          {events.map((event, i) => (
            <TimelineNode
              key={event.id}
              event={event}
              isLast={i === events.length - 1}
            />
          ))}
        </div>
      )}
    </div>
  )
}
