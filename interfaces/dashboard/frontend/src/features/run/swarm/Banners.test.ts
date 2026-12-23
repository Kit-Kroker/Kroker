import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/control-plane/schema'
import Banners from './Banners.vue'

// T2002 RED: the swarm banners (v14 §5.5; FR-SWM-033, FR-SWM-036; FR-X-018;
// P:1425-1441). The Brain-edit rejection, the merge gate with its approve,
// and the merged banner.

type SwarmRun = components['schemas']['SwarmRun']

const run = (over: Partial<SwarmRun>): SwarmRun =>
  ({
    id: 'swarm-1',
    project: { id: 'prj_billing', name: 'Billing' },
    mode: 'swarm',
    source: 'console',
    outcome: 'running',
    external_reference: null,
    title: 'Swarm',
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
    state: 'running',
    progress: { done: 5, total: 6 },
    criteria: [],
    roster: [],
    bounds: {
      budget_usd: 20,
      budget_used_usd: 0,
      max_claims: 20,
      claims_used: 0,
      wall_clock_h: 2,
      wall_clock_used_h: 0,
    },
    rejection: null,
    merge: null,
    ...over,
  }) as SwarmRun

const VERIFIED = [
  { text: 'A', agent_says: 'done', verification: 'verified_by_kroker' },
  { text: 'B', agent_says: 'done', verification: 'verified_by_person' },
] as SwarmRun['criteria']

const mountBanners = (r: SwarmRun, canManage = true, busy = false) =>
  mount(Banners, {
    props: { run: r, canApprove: canManage, busy },
    global: {
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
  })

describe('Banners', () => {
  it('the rejection banner names the edit and links Brain when paused on it', () => {
    const w = mountBanners(
      run({ rejection: 'builder-2 read flagged v7', state: 'paused_on_brain_edit' }),
    )
    const banner = w.get('[data-testid="swarm-rejection-banner"]')
    expect(banner.text()).toContain('builder-2 read flagged v7')
    expect(banner.text()).toContain(' The swarm waits until it is reverted.')
    const link = banner.find('a')
    expect(link.attributes('href')).toBe('/brain?tab=edits')
    expect(link.text()).toBe('Review the edit in Brain →')
    w.unmount()

    const running = mountBanners(run({ rejection: 'builder-2 read flagged v7', state: 'running' }))
    expect(running.get('[data-testid="swarm-rejection-banner"]').text()).not.toContain(
      'The swarm waits until it is reverted.',
    )
    running.unmount()

    expect(mountBanners(run({})).find('[data-testid="swarm-rejection-banner"]').exists()).toBe(
      false,
    )
  })

  it('the merge gate: verified reads the PR line and offers the approve to a manager', async () => {
    const w = mountBanners(
      run({ merge: { gate_open: true, pr_number: 4711, merged: false }, criteria: VERIFIED }),
    )
    const banner = w.get('[data-testid="swarm-merge-gate-banner"]')
    expect(banner.text()).toContain(
      `Reached the merge gate. All criteria are verified. PR #${4711} waits for the Tech lead.`,
    )
    const approve = banner.get('[data-testid="swarm-approve-merge"]')
    expect(approve.text()).toBe('Approve merge')
    await approve.trigger('click')
    expect(w.emitted('approve')).toHaveLength(1)
    w.unmount()

    // without a PR number the sentence changes
    const noPr = mountBanners(
      run({ merge: { gate_open: true, pr_number: null, merged: false }, criteria: VERIFIED }),
    )
    expect(noPr.get('[data-testid="swarm-merge-gate-banner"]').text()).toContain(
      'Reached the merge gate. All criteria are verified. The merge waits for the Tech lead.',
    )
    noPr.unmount()
  })

  it('an unverified gate carries no approve; a busy approve is disabled', () => {
    const w = mountBanners(run({ merge: { gate_open: true, pr_number: 4711, merged: false } }))
    const banner = w.get('[data-testid="swarm-merge-gate-banner"]')
    expect(banner.text()).toBe('The merge gate is open. Not every criterion is verified yet.')
    expect(banner.find('[data-testid="swarm-approve-merge"]').exists()).toBe(false)
    w.unmount()

    const busy = mountBanners(
      run({ merge: { gate_open: true, pr_number: 4711, merged: false }, criteria: VERIFIED }),
      true,
      true,
    )
    expect(
      (busy.get('[data-testid="swarm-approve-merge"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    busy.unmount()

    const reader = mountBanners(
      run({ merge: { gate_open: true, pr_number: 4711, merged: false }, criteria: VERIFIED }),
      false,
    )
    expect(reader.find('[data-testid="swarm-approve-merge"]').exists()).toBe(false)
    reader.unmount()
  })

  it('the merged banner reads the PR, or the plain completion', () => {
    const w = mountBanners(
      run({
        merge: { gate_open: false, pr_number: 4711, merged: true },
        state: 'merged',
        outcome: 'completed',
      }),
    )
    expect(w.get('[data-testid="swarm-merged-banner"]').text()).toBe(
      `Merged · PR #${4711} · the swarm is completed. Kroker wrote the outcome to the run.`,
    )
    w.unmount()

    const noPr = mountBanners(
      run({
        merge: { gate_open: false, pr_number: null, merged: true },
        state: 'merged',
        outcome: 'completed',
      }),
    )
    expect(noPr.get('[data-testid="swarm-merged-banner"]').text()).toBe(
      'Merged · the swarm is completed. Kroker wrote the outcome to the run.',
    )
    noPr.unmount()
  })
})
