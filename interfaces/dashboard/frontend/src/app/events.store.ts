import { ref } from 'vue'
import { defineStore } from 'pinia'

export const KNOWN_EVENT_TYPES = [
  'run.started',
  'run.outcome_changed',
  'decision.opened',
  'decision.closed',
  'card.proposed',
  'message.posted',
  'swarm.counters_changed',
  'session.state_changed',
] as const

export type KnownEventType = (typeof KNOWN_EVENT_TYPES)[number]

export interface EventHintPayload {
  type: KnownEventType
  sequence: number
  project_id: string
  run_id?: string | null
  decision_id?: string
  thread_id?: string
  card_id?: string
  message_id?: string
  session_id?: string
}

export type StreamConnectionState = 'disconnected' | 'connecting' | 'connected' | 'reconnecting'
export type HintListener = (hint: EventHintPayload) => void
export type ReconnectListener = () => void

const KNOWN_SET = new Set<string>(KNOWN_EVENT_TYPES)

export function parseEventHint(raw: unknown): EventHintPayload | null {
  if (!raw || typeof raw !== 'object') return null
  const record = raw as Record<string, unknown>
  if (typeof record.type !== 'string' || !KNOWN_SET.has(record.type)) return null
  if (
    typeof record.sequence !== 'number' ||
    !Number.isInteger(record.sequence) ||
    record.sequence < 1
  ) {
    return null
  }
  if (typeof record.project_id !== 'string' || record.project_id.length === 0) return null
  return record as unknown as EventHintPayload
}

export async function reconcileOptimistic<T>(opts: {
  snapshot: () => T
  apply: () => void
  commit: () => Promise<boolean>
  rollback: (previous: T) => void
}): Promise<boolean> {
  const previous = opts.snapshot()
  opts.apply()
  try {
    const ok = await opts.commit()
    if (!ok) opts.rollback(previous)
    return ok
  } catch {
    opts.rollback(previous)
    return false
  }
}

export const useEventsStore = defineStore('events', () => {
  const state = ref<StreamConnectionState>('disconnected')
  const lastSequence = ref(0)
  const reconnectCount = ref(0)

  const hintListeners = new Set<HintListener>()
  const reconnectListeners = new Set<ReconnectListener>()
  let source: EventSource | null = null

  function onHint(listener: HintListener): () => void {
    hintListeners.add(listener)
    return () => hintListeners.delete(listener)
  }

  function onReconnect(listener: ReconnectListener): () => void {
    reconnectListeners.add(listener)
    return () => reconnectListeners.delete(listener)
  }

  function notifyReconnect(): void {
    reconnectCount.value += 1
    for (const fn of reconnectListeners) fn()
  }

  function ingestHint(raw: unknown): boolean {
    const hint = parseEventHint(raw)
    if (!hint) return false
    if (hint.sequence <= lastSequence.value) return false
    const hadGap = lastSequence.value > 0 && hint.sequence > lastSequence.value + 1
    lastSequence.value = hint.sequence
    if (hadGap) notifyReconnect()
    for (const fn of hintListeners) fn(hint)
    return true
  }

  function handleMessageEvent(ev: MessageEvent<string>): void {
    try {
      const parsed: unknown = JSON.parse(ev.data)
      ingestHint(parsed)
    } catch {
      /* ignore malformed frame */
    }
  }

  function connect(
    url = '/api/v1/events',
    EventSourceImpl: typeof EventSource | undefined = typeof EventSource !== 'undefined'
      ? EventSource
      : undefined,
  ): void {
    if (source) {
      source.close()
      source = null
    }
    if (!EventSourceImpl) {
      state.value = 'disconnected'
      return
    }
    state.value = 'connecting'
    const es = new EventSourceImpl(url, { withCredentials: true })
    source = es

    es.addEventListener('open', () => {
      const recovering = state.value === 'reconnecting'
      state.value = 'connected'
      if (recovering) notifyReconnect()
    })
    es.addEventListener('error', () => {
      if (state.value !== 'disconnected') state.value = 'reconnecting'
    })
    es.addEventListener('message', (e) => handleMessageEvent(e as MessageEvent<string>))
    for (const eventType of KNOWN_EVENT_TYPES) {
      es.addEventListener(eventType, (e) => handleMessageEvent(e as MessageEvent<string>))
    }
  }

  function disconnect(): void {
    if (source) {
      source.close()
      source = null
    }
    state.value = 'disconnected'
  }

  return {
    state,
    lastSequence,
    reconnectCount,
    onHint,
    onReconnect,
    ingestHint,
    connect,
    disconnect,
  }
})
