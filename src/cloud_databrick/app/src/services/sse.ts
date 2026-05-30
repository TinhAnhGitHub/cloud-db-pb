export interface SseEvent {
  event: string
  data: unknown
}

export async function* iterateSseEvents(
  response: Response,
  signal?: AbortSignal,
): AsyncGenerator<SseEvent, void, unknown> {
  if (!response.body) {
    throw new Error('Response body is null')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      if (signal?.aborted) {
        await reader.cancel()
        break
      }

      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const frames = buffer.split('\n\n')
      buffer = frames.pop() ?? ''

      for (const frame of frames) {
        const lines = frame.split('\n')
        let eventName = 'message'
        let dataLine = ''

        for (const line of lines) {
          if (line.startsWith('event: ')) {
            eventName = line.slice(7).trim()
          } else if (line.startsWith('data: ')) {
            dataLine = line.slice(6)
          } else if (line.startsWith('data:')) {
            dataLine = line.slice(5).trimStart()
          }
        }

        if (!dataLine || dataLine === '[DONE]') continue

        let parsed: unknown
        try {
          parsed = JSON.parse(dataLine)
        } catch {
          parsed = dataLine
        }

        yield { event: eventName, data: parsed }
      }
    }
  } finally {
    reader.releaseLock()
  }
}

export async function readSseStream(
  response: Response,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  for await (const event of iterateSseEvents(response, signal)) {
    onEvent(event)
  }
}

export async function fetchSse(
  url: string,
  init: RequestInit,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(url, { ...init, signal })

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`
    try {
      const payload = (await response.json()) as { detail?: string; error?: string }
      if (payload?.detail) message = payload.detail
      else if (payload?.error) message = payload.error
    } catch {
      // keep default fallback
    }
    throw new Error(message)
  }

  await readSseStream(response, onEvent, signal)
}
