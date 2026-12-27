import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import RunHeader from './RunHeader.vue'

// T1801 RED: the run page bar (v14 §5.1; FR-RUN-001; P:98-147). Props: run,
// tab, hasGraph, canCancel, cancelling, shortcut. Emits: back, update:tab,
// design, chat, cancel. The state's words and tone come from runCopy.

type Run = components['schemas']['Run']
type ChainRun = components['schemas']['ChainRun']

const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana' }

function makeRun(state: ChainRun['state'] = 'running', overrides: Partial<ChainRun> = {}): Run {
  return {
    id: 'run_hdr_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: 'ENG-412',
    title: 'CSV export for billing reports',
    where: ['code'],
    graph_sha: '3f7a1c9e2b8d4a6f0c1e2b3a4d5f6e7a8b9c0d1e',
    graph_name: 'standard',
    started_by: DANA,
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 9050,
    cost_usd: 4.12,
    budget_usd: 20,
    budget_threshold_usd: null,
    budget_crossings: 0,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    state,
    progress: { done: 2, total: 7 },
    pipeline: 'default',
    dev_note: null,
    ...overrides,
  } as Run
}

const mountHeader = (props: Record<string, unknown> = {}) =>
  mount(RunHeader, {
    props: {
      run: makeRun(),
      tab: 'graph',
      hasGraph: true,
      canCancel: true,
      cancelling: false,
      shortcut: 'Ctrl+J',
      ...props,
    },
  })

describe('RunHeader', () => {
  it('the bar reads Work, the id, the title and the state, in that order', () => {
    const w = mountHeader()
    const bar = w.get('[data-testid="run-header"]')
    expect(w.get('[data-testid="run-back"]').text()).toBe('Work')
    expect(bar.text()).toContain('/')
    expect(w.get('[data-testid="run-id"]').text()).toBe('run_hdr_01')
    expect(w.get('[data-testid="run-title"]').text()).toBe('CSV export for billing reports')
    expect(w.get('[data-testid="run-state"]').text()).toBe('running')
    // the parts sit in order
    const html = bar.element.innerHTML
    expect(html.indexOf('run-back')).toBeLessThan(html.indexOf('run-id'))
    expect(html.indexOf('run-id')).toBeLessThan(html.indexOf('run-title'))
    expect(html.indexOf('run-title')).toBeLessThan(html.indexOf('run-state'))
    w.unmount()
  })

  it.each([
    ['running', 'running', 'is-running'],
    ['waiting_on_you', 'waiting on you', 'is-waiting'],
    ['paused_on_brain_edit', 'paused on a Brain edit', 'is-waiting'],
    ['at_merge_gate', 'at the merge gate', 'is-waiting'],
    ['waiting_on_tech_lead', 'waiting on the Tech lead', 'is-waiting'],
    ['completed', 'completed', 'is-done'],
    ['merged', 'merged', 'is-done'],
    ['starting', 'starting', 'is-idle'],
  ])('a %s run reads "%s" with the %s tone', (state, text, tone) => {
    const w = mountHeader({ run: makeRun(state as ChainRun['state']) })
    const stateEl = w.get('[data-testid="run-state"]')
    expect(stateEl.text()).toBe(text)
    expect(stateEl.classes()).toContain(tone)
    w.unmount()
  })

  it('an unknown state shows as it came with no tone', () => {
    const w = mountHeader({ run: makeRun('weird_state' as ChainRun['state']) })
    const stateEl = w.get('[data-testid="run-state"]')
    expect(stateEl.text()).toBe('weird_state')
    expect(stateEl.classes().filter((cls) => cls.startsWith('is-'))).toEqual([])
    w.unmount()
  })

  it('the tabs follow the tab prop and emit update:tab', async () => {
    const w = mountHeader()
    expect(w.get('[data-testid="segment-graph"]').attributes('aria-checked')).toBe('true')
    expect(w.get('[data-testid="segment-board"]').attributes('aria-checked')).toBe('false')
    await w.get('[data-testid="segment-board"]').trigger('click')
    expect(w.emitted('update:tab')).toEqual([['board']])
    await w.get('[data-testid="segment-graph"]').trigger('click')
    expect(w.emitted('update:tab')).toEqual([['board'], ['graph']])
    w.unmount()

    const board = mountHeader({ tab: 'board' })
    expect(board.get('[data-testid="segment-board"]').attributes('aria-checked')).toBe('true')
    expect(board.get('[data-testid="segment-graph"]').attributes('aria-checked')).toBe('false')
    board.unmount()
  })

  it('the mode switch shows only for a graph on the Graph tab; design emits and Observe stays', async () => {
    const withoutGraph = mountHeader({ hasGraph: false })
    expect(withoutGraph.find('[data-testid="segment-observe"]').exists()).toBe(false)
    withoutGraph.unmount()

    const onBoard = mountHeader({ tab: 'board' })
    expect(onBoard.find('[data-testid="segment-observe"]').exists()).toBe(false)
    onBoard.unmount()

    const w = mountHeader()
    expect(w.get('[data-testid="segment-observe"]').attributes('aria-checked')).toBe('true')
    expect(w.get('[data-testid="segment-design"]').attributes('aria-checked')).toBe('false')
    await w.get('[data-testid="segment-design"]').trigger('click')
    expect(w.emitted('design')).toHaveLength(1)
    expect(w.emitted('update:tab')).toBeUndefined()
    // the switch stays on Observe
    expect(w.get('[data-testid="segment-observe"]').attributes('aria-checked')).toBe('true')
    w.unmount()
  })

  it('the Chat button shows the shortcut and emits chat', async () => {
    const w = mountHeader()
    expect(w.get('[data-testid="run-chat"]').text()).toContain('Chat')
    expect(w.get('[data-testid="run-chat-key"]').text()).toBe('Ctrl+J')
    await w.get('[data-testid="run-chat"]').trigger('click')
    expect(w.emitted('chat')).toHaveLength(1)
    w.unmount()
  })

  it('the Cancel button shows only when the caller may cancel, and disables while cancelling', async () => {
    const without = mountHeader({ canCancel: false })
    expect(without.find('[data-testid="run-cancel-btn"]').exists()).toBe(false)
    without.unmount()

    const w = mountHeader()
    expect(w.get('[data-testid="run-cancel-btn"]').text()).toBe('Cancel run')
    await w.get('[data-testid="run-cancel-btn"]').trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
    w.unmount()

    const cancelling = mountHeader({ cancelling: true })
    expect(
      (cancelling.get('[data-testid="run-cancel-btn"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    cancelling.unmount()
  })

  it('back emits back', async () => {
    const w = mountHeader()
    await w.get('[data-testid="run-back"]').trigger('click')
    expect(w.emitted('back')).toHaveLength(1)
    w.unmount()
  })
})
