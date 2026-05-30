import { useState, useEffect, useRef } from 'react'
import { useTimelineStore } from '../../stores/timelineStore'
import type { AgentPhase } from '../../types/timeline'

const thinkingMessages = [
  'Analyzing your request...',
  'Preparing query plan...',
  'Evaluating data sources...',
  'Checking table schemas...',
  'Formulating response...',
]

const phaseMessages: Partial<Record<AgentPhase, string>> = {
  initializing: 'Getting ready...',
  thinking: 'Thinking through your request...',
  'using-tool': 'Working with tools...',
  processing: 'Processing results...',
  finalizing: 'Preparing final answer...',
}

export function ThinkingIndicator() {
  const phase = useTimelineStore((s) => s.phase)
  const events = useTimelineStore((s) => s.events)
  const [microStatus, setMicroStatus] = useState(0)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    if (phase === 'idle' || phase === 'complete' || phase === 'error') {
      if (intervalRef.current) clearInterval(intervalRef.current)
      return
    }

    intervalRef.current = setInterval(() => {
      setMicroStatus((prev) => (prev + 1) % thinkingMessages.length)
    }, 2000)

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
    }
  }, [phase])

  if (phase === 'idle' || phase === 'complete') return null

  const phaseLabel = phaseMessages[phase] ?? 'Working...'
  const lastEvent = events[events.length - 1]
  const currentActivity =
    lastEvent?.status === 'running' ? lastEvent.label : thinkingMessages[microStatus]

  return (
    <div className="thinking-indicator">
      <div className="thinking-pulse" />
      <div className="thinking-content">
        <span className="thinking-phase">{phaseLabel}</span>
        <span className="thinking-activity">{currentActivity}</span>
      </div>
    </div>
  )
}
