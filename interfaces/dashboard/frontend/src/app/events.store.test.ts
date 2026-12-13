import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { reconcileOptimistic, useEventsStore, type EventHintPayload } from './events.store'

class FakeEventSource {
  static instances: FakeEventSource[] = []
  listeners = new Map<string, Array<(e: Event | MessageEvent<string>) => void>>()
  closed = false

  constructor(public url: string) {
    FakeEventSource.instances.push(this)
  }

  addEventListener(type: string, fn: (e: Event | MessageEvent<string>) => void): void {
    const list = this.listeners.get(type) ?? []
    list.push(fn)
    this.listeners.set(type, list)
  }

  emit(type: string, data?: string): void {
    const event = data !== undefined ? ({ data } as MessageEvent<string>) : ({ type } as Event)
    for (const fn of this.listeners.get(type) ?? []) fn(event)
  }

  close(): void {
    this.closed = true
  }
}

describe('useEventsStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    FakeEventSource.instances = []
  })

  it('dispatches known hints, ignores unknown types, and deduplicates sequences', () => {
    const events = useEventsStore()
    const seen: EventHintPayload[] = []
    events.onHint((h) => seen.push(h))

    expect(
      events.ingestHint({
        type: 'run.started',
        sequence: 7,
        project_id: 'prj_billing_01',
        run_id: 'run-7',
      }),
    ).toBe(true)
    expect(
      events.ingestHint({
        type: 'run.started',
        sequence: 7,
        project_id: 'prj_billing_01',
        run_id: 'run-7',
      }),
    ).toBe(false)
    expect(
      events.ingestHint({
        type: 'future.unknown_event',
        sequence: 8,
        project_id: 'prj_billing_01',
      }),
    ).toBe(false)

    expect(seen).toHaveLength(1)
    expect(events.lastSequence).toBe(7)
  })

  it('triggers reconnect refetch on sequence gaps and EventSource recovery', () => {
    const events = useEventsStore()
    const onReconnect = vi.fn()
    events.onReconnect(onReconnect)

    events.connect('/api/v1/events', FakeEventSource as unknown as typeof EventSource)
    const es = FakeEventSource.instances[0]
    es.emit('open')
    expect(events.state).toBe('connected')

    es.emit(
      'run.started',
      JSON.stringify({
        type: 'run.started',
        sequence: 1,
        project_id: 'prj_billing_01',
        run_id: 'r1',
      }),
    )
    es.emit(
      'decision.opened',
      JSON.stringify({
        type: 'decision.opened',
        sequence: 5,
        project_id: 'prj_billing_01',
        run_id: 'r1',
        decision_id: 'dec_1',
      }),
    )
    expect(onReconnect).toHaveBeenCalledTimes(1)

    es.emit('error')
    expect(events.state).toBe('reconnecting')
    es.emit('open')
    expect(events.state).toBe('connected')
    expect(onReconnect).toHaveBeenCalledTimes(2)

    events.disconnect()
    expect(es.closed).toBe(true)
    expect(events.state).toBe('disconnected')
  })

  it('reconciles optimistic updates and rolls back on failure', async () => {
    let value = 'dark'
    const ok = await reconcileOptimistic({
      snapshot: () => value,
      apply: () => {
        value = 'light'
      },
      commit: async () => true,
      rollback: (prev) => {
        value = prev
      },
    })
    expect(ok).toBe(true)
    expect(value).toBe('light')

    const failed = await reconcileOptimistic({
      snapshot: () => value,
      apply: () => {
        value = 'dark'
      },
      commit: async () => false,
      rollback: (prev) => {
        value = prev
      },
    })
    expect(failed).toBe(false)
    expect(value).toBe('light')
  })
})
