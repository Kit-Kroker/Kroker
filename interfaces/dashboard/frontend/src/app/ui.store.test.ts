import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useUiStore } from './ui.store'

// T1403 (FR-X-012): toast auto-dismiss durations — success/info 2.8s,
// failed 5.2s. The shell/Toasts component renders whatever the store holds,
// so the durations are pinned here at the source.
describe('ui.store toast durations (FR-X-012)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('a done toast dismisses after 2.8s', () => {
    const ui = useUiStore()
    ui.toast('saved', 'done')
    expect(ui.toasts).toHaveLength(1)
    vi.advanceTimersByTime(2799)
    expect(ui.toasts, 'still visible at 2.799s').toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(ui.toasts, 'gone at 2.8s').toHaveLength(0)
  })

  it('a failed toast lasts 5.2s', () => {
    const ui = useUiStore()
    ui.toast('boom', 'failed')
    expect(ui.toasts).toHaveLength(1)
    vi.advanceTimersByTime(5199)
    expect(ui.toasts, 'still visible at 5.199s').toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(ui.toasts, 'gone at 5.2s').toHaveLength(0)
  })

  it('the default kind dismisses like a success (2.8s)', () => {
    const ui = useUiStore()
    ui.toast('plain')
    vi.advanceTimersByTime(2799)
    expect(ui.toasts).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(ui.toasts).toHaveLength(0)
  })
})
