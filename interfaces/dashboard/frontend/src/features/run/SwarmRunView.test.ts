import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import SwarmRunView from './SwarmRunView.vue'
import type { components } from '../../api/generated/control-plane/schema'

type SwarmRun = components['schemas']['SwarmRun']
type Decision = components['schemas']['Decision']

const server = useMswServer()

function makeSwarmRun(overrides: Partial<SwarmRun> = {}): SwarmRun {
  return {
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
    needs_me: true,
    waiting_on: 'Tess',
    rerun_of: null,
    state: 'at_merge_gate',
    progress: { done: 5, total: 6 },
    criteria: [
      {
        text: 'Every public endpoint answers within 200 ms',
        agent_says: 'done',
        verification: 'verified_by_person',
        verified_by: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      },
      {
        text: 'Load test holds 500 req/s',
        agent_says: 'done',
        verification: 'verified_by_kroker',
      },
    ],
    roster: [
      {
        session_id: 'sess_01',
        agent: 'agt_builder_01',
        kind: 'internal',
        harness: 'opencode',
        role: 'builder',
        locked: true,
        family: 'anthropic',
        model: 'claude-sonnet',
        active: true,
        claim: 'the load test',
        spend_usd: 1.25,
      },
    ],
    bounds: {
      budget_usd: 20,
      budget_used_usd: 3.5,
      max_claims: 20,
      claims_used: 2,
      wall_clock_h: 2,
      wall_clock_used_h: 0.4,
    },
    rejection: 'Rejected T4 because builder-2 read flagged v7',
    merge: { gate_open: true, pr_number: 4711, merged: false },
    ...overrides,
  }
}

const sampleDecisions: Decision[] = [
  {
    id: 'dec_merge_1',
    version: 1,
    kind: 'gate.merge',
    label: 'Merge gate',
    run_id: 'feature-search-dark-launch',
    project: { id: 'prj_billing_01', name: 'Billing' },
    work_item: null,
    routed_role: 'tech_lead',
    waiting_on: [{ id: 'usr_tess', kind: 'person', display_name: 'Tess' }],
    also_sent_to: [],
    thread_id: null,
    title: 'Approve merge?',
    lead: 'All criteria verified',
    facts: [{ zone: 'system', text: '3 of 3 criteria verified' }],
    answers: [
      { id: 'approve', label: 'Approve merge', tone: 'primary' },
      { id: 'reject', label: 'Reject', tone: 'danger' },
    ],
    technical: { type: 'gate.merge', run: 'feature-search-dark-launch', thread: null },
    prompt: null,
    state: 'open',
    opened_at: '2026-12-01T10:00:00Z',
  },
]

function seedAuth(kind: 'person' | 'agent_session' = 'person') {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'person'
        ? { id: 'usr_tess', kind: 'person', display_name: 'Tess' }
        : { id: 'ses_agent_1', kind: 'agent_session', display_name: 'agent-1' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role: 'tech_lead',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

describe('SwarmRunView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders Swarm header, 3 bound bars, dual-zone criteria, roster, banners, activity, and steer', async () => {
    seedAuth('person')
    let steerBody: Record<string, unknown> | null = null
    server.use(
      http.post('*/api/v1/runs/:run_id/steer', async ({ request }) => {
        steerBody = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({
          run_id: 'feature-search-dark-launch',
          agent: steerBody.agent ?? null,
          delivery: 'delivered',
          recorded_by: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
        })
      }),
    )

    const wrapper = mount(SwarmRunView, {
      props: { run: makeSwarmRun(), decisions: sampleDecisions },
      global: {
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()

    expect(wrapper.get('[data-testid="swarm-criteria-count"]').text()).toBe(
      '2 of 2 criteria verified',
    )
    expect(wrapper.get('[data-testid="swarm-bounds"]').text()).toContain('Budget')
    expect(wrapper.get('[data-testid="swarm-bounds"]').text()).toContain('Claims')
    expect(wrapper.get('[data-testid="swarm-bounds"]').text()).toContain('Wall-clock')
    expect(wrapper.get('[data-testid="swarm-rejection-banner"]').text()).toContain(
      'Review the edit in Brain →',
    )
    expect(wrapper.get('[data-testid="swarm-criteria"]').text()).toContain('Agent says: done')
    expect(wrapper.get('[data-testid="swarm-criteria"]').text()).toContain(
      'Verified by Tess (person)',
    )
    expect(wrapper.get('[data-testid="roster-slot-sess_01"]').text()).toContain(
      'role builder · locked · anthropic · claude-sonnet',
    )
    expect(wrapper.get('[data-testid="swarm-activity"]').text()).toContain('kroker')

    await wrapper.get('[data-testid="swarm-steer-target"]').setValue('sess_01')
    await wrapper.get('[data-testid="swarm-steer-input"]').setValue('Focus on p95 latency')
    await wrapper.get('.steer-form').trigger('submit')
    await flushPromises()

    expect(steerBody).toEqual({ text: 'Focus on p95 latency', agent: 'sess_01' })
    expect(wrapper.get('[data-testid="swarm-steer-status"]').text()).toBe('Delivered to swarm')

    await wrapper.get('[data-testid="swarm-tab-board"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="run-board-tab"]').exists()).toBe(true)
    // the swarm board is the grid only: no page head
    expect(wrapper.find('[data-testid="run-board-head"]').exists()).toBe(false)
  })

  it('the board loads on mount and the left column holds on every tab (T2001)', async () => {
    seedAuth('person')
    const wrapper = mount(SwarmRunView, {
      props: { run: makeSwarmRun(), decisions: sampleDecisions },
      global: {
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()

    // the board is the default tab
    expect(wrapper.find('[data-testid="run-board-tab"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-left"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-criteria"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-roster"]').exists()).toBe(true)

    await wrapper.get('[data-testid="swarm-tab-recall"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="swarm-left"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-criteria"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-roster"]').exists()).toBe(true)

    // the overview tab is gone
    expect(wrapper.find('[data-testid="swarm-tab-overview"]').exists()).toBe(false)
  })

  it('suppresses steer, cancel, and decision controls for agent principals (rule 15)', async () => {
    seedAuth('agent_session')
    const wrapper = mount(SwarmRunView, {
      props: { run: makeSwarmRun(), decisions: sampleDecisions },
      global: {
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="swarm-steer"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="swarm-cancel-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="decision-option-approve"]').exists()).toBe(false)
  })
})
