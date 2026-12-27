// T1803: reads a session's events (FR-RUN-010). The stream stays open while
// the session runs, so its events are handed over as they arrive; a plain
// JSON answer is read whole. Aborting the signal closes the stream.
import type { components as DataPlane } from '../../api/generated/data-plane/schema'

type SessionEvent = DataPlane['schemas']['SessionEvent']

export async function readSessionEvents(
  url: string,
  headers: Record<string, string>,
  signal: AbortSignal,
  onEvents: (events: SessionEvent[]) => void,
): Promise<void> {
  const res = await globalThis.fetch(url, { headers, signal })
  if (signal.aborted) return
  if (!res.ok) throw new Error(`session events: ${res.status}`)

  if (!res.headers.get('content-type')?.includes('text/event-stream') || !res.body) {
    const data = (await res.json()) as SessionEvent[] | { items?: SessionEvent[] }
    if (!signal.aborted) onEvents(Array.isArray(data) ? data : (data.items ?? []))
    return
  }

  const reader = res.body.getReader()
  const cancel = () => void reader.cancel().catch(() => {})
  signal.addEventListener('abort', cancel)
  const decoder = new TextDecoder()
  let pending = ''
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read()
      pending += done ? '\n' : decoder.decode(value, { stream: true })
      const lines = pending.split('\n')
      pending = lines.pop() ?? ''
      const events: SessionEvent[] = []
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        try {
          events.push(JSON.parse(line.slice(5).trim()) as SessionEvent)
        } catch {
          /* skip a malformed line */
        }
      }
      if (events.length > 0 && !signal.aborted) onEvents(events)
      if (done) return
    }
  } finally {
    signal.removeEventListener('abort', cancel)
  }
}
