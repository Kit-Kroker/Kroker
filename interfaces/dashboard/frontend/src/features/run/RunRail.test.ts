import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import RunRail from './RunRail.vue'
// T1801 RED: the run rail (v14 §5.1; FR-RUN-001; P:150-172, P:220-222).
// Props: run, graphName, decision. Emits open-decision (the decision's id).
// The pill capitalises stateText; the legend walks OUTCOME_LEGEND in order.

type Run = components['schemas']['Run']
type ChainRun = components['schemas']['ChainRun']
type Decision = components['schemas']['Decision']

const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana' }

function makeRun(overrides: Partial<ChainRun> = {}): Run {
  return {
    id: 'run_rail_01',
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
    state: 'running',
    progress: { done: 2, total: 7 },
    pipeline: 'default',
    dev_note: null,
    ...overrides,
  } as Run
}

const TOOL_DECISION = {
  id: 'dec_tool_01',
  version: 3,
  kind: 'tool_escalation',
  label: 'Tool escalation',
  title: 'Tool escalation on code',
  state: 'open',
  run_id: 'run_rail_01',
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  work_item: 'T-04',
} as Decision

const mountRail = (props: Record<string, unknown> = {}) =>
  mount(RunRail, {
    props: {
      run: makeRun(),
      graphName: 'standard',
      decision: null,
      ...props,
    },
  })

describe('RunRail', () => {
  it.each([
    ['running', 'Running', 'is-running'],
    ['waiting_on_you', 'Waiting on you', 'is-waiting'],
    ['paused_on_brain_edit', 'Paused on a Brain edit', 'is-waiting'],
    ['at_merge_gate', 'At the merge gate', 'is-waiting'],
    ['waiting_on_tech_lead', 'Waiting on the Tech lead', 'is-waiting'],
    ['completed', 'Completed', 'is-done'],
    ['merged', 'Merged', 'is-done'],
    ['starting', 'Starting', 'is-idle'],
  ])('the pill reads "%s" capitalised with the %s tone', (state, text, tone) => {
    const w = mountRail({ run: makeRun({ state: state as ChainRun['state'] }) })
    const pill = w.get('[data-testid="run-rail-state"]')
    expect(pill.text()).toBe(text)
    expect(pill.classes()).toContain(tone)
    expect(pill.find('.dot').exists()).toBe(true)
    w.unmount()
  })

  it('the progress text reads the nodes and the fill spans done over total', () => {
    const w = mountRail()
    expect(w.get('[data-testid="run-rail-progress"]').text()).toBe('2 of 7 nodes')
    const fill = w.get('[data-testid="run-rail-bar"] > div')
    const pct = parseFloat(fill.element.style.width)
    expect(pct).toBeGreaterThan(0)
    expect(Math.abs(pct - (2 / 7) * 100)).toBeLessThanOrEqual(0.5)
    w.unmount()
  })

  it('Spend reads $4.12, or unpriced for a null cost', () => {
    const priced = mountRail()
    expect(priced.get('[data-testid="run-rail-spend"]').text()).toBe('$4.12')
    priced.unmount()
    const unpriced = mountRail({ run: makeRun({ cost_usd: null }) })
    expect(unpriced.get('[data-testid="run-rail-spend"]').text()).toBe('unpriced')
    unpriced.unmount()
  })

  it('Elapsed reads the shared label', () => {
    const w = mountRail({
      run: makeRun({ elapsed_s: 42 }),
    })
    expect(w.get('[data-testid="run-rail-elapsed"]').text()).toBe('42s')
    w.unmount()
    const five = mountRail({ run: makeRun({ elapsed_s: 300 }) })
    expect(five.get('[data-testid="run-rail-elapsed"]').text()).toBe('5m')
    five.unmount()
    const hourAndHalf = mountRail({ run: makeRun({ elapsed_s: 5400 }) })
    expect(hourAndHalf.get('[data-testid="run-rail-elapsed"]').text()).toBe('1h 30m')
    hourAndHalf.unmount()
  })

  it('the graph chip reads name · mode, or an em dash without a name', () => {
    const w = mountRail()
    expect(w.get('[data-testid="run-rail-graph"]').text()).toBe('standard · chain')
    w.unmount()
    const bare = mountRail({ graphName: null })
    expect(bare.get('[data-testid="run-rail-graph"]').text()).toBe('—')
    bare.unmount()
  })

  it('the budget chip reads $20, or no limit', () => {
    const w = mountRail()
    expect(w.get('[data-testid="run-rail-budget"]').text()).toBe('$20')
    w.unmount()
    const open = mountRail({ run: makeRun({ budget_usd: null }) })
    expect(open.get('[data-testid="run-rail-budget"]').text()).toBe('no limit')
    open.unmount()
  })

  it('the legend lists the six outcomes in order with their tones', () => {
    const w = mountRail()
    const items = w.findAll('[data-testid^="run-legend-"]')
    expect(items.map((item) => item.attributes('data-testid'))).toEqual([
      'run-legend-completed',
      'run-legend-running',
      'run-legend-queued',
      'run-legend-escalated',
      'run-legend-failed',
      'run-legend-rejected',
    ])
    const tones: Array<[string, string]> = [
      ['run-legend-completed', 'is-done'],
      ['run-legend-running', 'is-running'],
      ['run-legend-queued', 'is-queued'],
      ['run-legend-escalated', 'is-waiting'],
      ['run-legend-failed', 'is-failed'],
      ['run-legend-rejected', 'is-failed'],
    ]
    for (const [hook, tone] of tones) {
      expect(w.get(`[data-testid="${hook}"]`).classes()).toContain(tone)
    }
    w.unmount()
  })

  it('without a decision there is no waiting button', () => {
    const w = mountRail()
    expect(w.find('[data-testid="run-waiting-decision"]').exists()).toBe(false)
    w.unmount()
  })

  it('the waiting button reads the joined sentence and emits the decision id', async () => {
    const w = mountRail({ decision: TOOL_DECISION })
    expect(w.get('[data-testid="run-waiting-decision"]').text()).toBe(
      '◉ Waiting on you · Tool escalation · code · T-04',
    )
    await w.get('[data-testid="run-waiting-decision"]').trigger('click')
    expect(w.emitted('open-decision')).toEqual([['dec_tool_01']])
    w.unmount()
  })

  it('without a work_item the sentence ends at the node', () => {
    const w = mountRail({
      decision: { ...TOOL_DECISION, work_item: undefined } as Decision,
    })
    expect(w.get('[data-testid="run-waiting-decision"]').text()).toBe(
      '◉ Waiting on you · Tool escalation · code',
    )
    w.unmount()
  })
})
