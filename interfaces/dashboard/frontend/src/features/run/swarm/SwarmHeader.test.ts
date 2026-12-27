import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/control-plane/schema'
import SwarmHeader from './SwarmHeader.vue'

// T2001 RED: the swarm header (v14 §5.5; FR-SWM-030..032; FR-X-018;
// P:1374-1386). The mode chip, the run id, the goal in words, the state
// banner, the criteria count, the cancel, and the three bound tiles.

type SwarmRun = components['schemas']['SwarmRun']

const run = (overrides: Partial<SwarmRun> = {}): SwarmRun =>
  ({
    id: 'feature-search-dark-launch',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
    mode: 'swarm',
    source: 'console',
    outcome: 'running',
    external_reference: null,
    title: 'Launch dark mode behind a flag',
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    started_at: '2026-12-01T09:12:00Z',
    ended_at: null,
    elapsed_s: 1200,
    cost_usd: 3.5,
    budget_usd: 20,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    state: 'at_merge_gate',
    progress: { done: 5, total: 6 },
    criteria: [
      { text: 'A', agent_says: 'done', verification: 'verified_by_kroker' },
      { text: 'B', agent_says: 'done', verification: 'verified_by_person' },
    ],
    roster: [],
    bounds: {
      budget_usd: 20,
      budget_used_usd: 18,
      max_claims: 20,
      claims_used: 2,
      wall_clock_h: 2,
      wall_clock_used_h: 0.4,
    },
    rejection: null,
    merge: null,
    ...overrides,
  }) as SwarmRun

const mountHeader = (over: { run?: SwarmRun; canCancel?: boolean; cancelling?: boolean } = {}) =>
  mount(SwarmHeader, {
    props: {
      run: over.run ?? run(),
      canCancel: over.canCancel ?? true,
      cancelling: over.cancelling ?? false,
    },
  })

describe('SwarmHeader', () => {
  it('the identity reads the mode chip, the run id and the observe link', () => {
    const w = mountHeader()
    expect(w.get('[data-testid="swarm-header"]').exists()).toBe(true)
    expect(w.text()).toContain('Swarm')
    expect(w.get('[data-testid="swarm-run-id"]').text()).toBe('feature-search-dark-launch')
    expect(w.get('[data-testid="swarm-observe"]').text()).toBe('Observe')
  })

  it('the goal reads the title through class B, or not recorded', () => {
    const w = mountHeader()
    expect(w.get('[data-testid="swarm-goal"]').text()).toBe('Launch dark mode behind a flag')
    w.unmount()
    const empty = mountHeader({ run: run({ title: '' }) })
    expect(empty.get('[data-testid="swarm-goal"]').text()).toBe('not recorded')
    empty.unmount()
    const escaped = mountHeader({ run: run({ title: 'Ship the **bold** plan' }) })
    expect(escaped.get('[data-testid="swarm-goal"]').text()).toBe('Ship the **bold** plan')
    escaped.unmount()
  })

  it('the state banner reads label and tone; the count reads the criteria line', () => {
    const w = mountHeader()
    const state = w.get('[data-testid="swarm-state"]')
    expect(state.text()).toBe('at the merge gate')
    expect(state.attributes('data-tone')).toBe('waiting')
    expect(w.get('[data-testid="swarm-criteria-count"]').text()).toBe('2 of 2 criteria verified')
    w.unmount()

    const failed = mountHeader({ run: run({ state: 'running', outcome: 'failed' }) })
    expect(failed.get('[data-testid="swarm-state"]').text()).toBe('failed')
    expect(failed.get('[data-testid="swarm-state"]').attributes('data-tone')).toBe('failed')
    failed.unmount()
  })

  it('cancel reads its two labels, disables while cancelling, and emits', async () => {
    const w = mountHeader()
    const cancel = w.get('[data-testid="swarm-cancel-btn"]')
    expect(cancel.text()).toBe('Cancel swarm')
    await cancel.trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
    w.unmount()

    const busy = mountHeader({ cancelling: true })
    const busyBtn = busy.get('[data-testid="swarm-cancel-btn"]')
    expect(busyBtn.text()).toBe('Cancelling…')
    expect((busyBtn.element as HTMLButtonElement).disabled).toBe(true)
    busy.unmount()

    const noCancel = mountHeader({ canCancel: false })
    expect(noCancel.find('[data-testid="swarm-cancel-btn"]').exists()).toBe(false)
    noCancel.unmount()
  })

  it('the three bound tiles read label, used, cap and the bar marks', () => {
    const w = mountHeader()
    const bounds = w.get('[data-testid="swarm-bounds"]')
    const budget = bounds.get('[data-testid="swarm-bound-budget"]')
    expect(budget.text()).toContain('Budget')
    expect(budget.text()).toContain('$18.00')
    expect(budget.text()).toContain('/ $20')
    const budgetBar = budget.get('[data-testid="bound-bar"]')
    expect(budgetBar.attributes('data-pct')).toBe('90')
    expect(budgetBar.attributes('data-warn')).toBe('true') // 90 > 85

    const claims = bounds.get('[data-testid="swarm-bound-claims"]')
    expect(claims.text()).toContain('Claims')
    expect(claims.text()).toContain('2')
    expect(claims.text()).toContain('/ 20')
    expect(claims.get('[data-testid="bound-bar"]').attributes('data-warn')).toBe('false')

    const wall = bounds.get('[data-testid="swarm-bound-wall"]')
    expect(wall.text()).toContain('Wall-clock')
    expect(wall.text()).toContain('24m')
    expect(wall.text()).toContain('/ 2h')
  })
})
