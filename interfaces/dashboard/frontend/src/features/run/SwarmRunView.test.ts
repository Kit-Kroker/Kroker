import { beforeEach, describe, expect, it, vi } from 'vitest'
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
    facts: [{ zone: 'system', text: '2 of 2 criteria verified' }],
    answers: [
      { id: 'approve', label: 'Approve merge', tone: 'primary', requires_text: false },
      { id: 'reject', label: 'Reject', tone: 'danger', requires_text: true },
    ],
    technical: { type: 'gate.merge', run: 'feature-search-dark-launch', thread: null },
    prompt: null,
    state: 'open',
    opened_at: '2026-12-01T10:00:00Z',
  },
]

function seedAuth(
  kind: 'person' | 'agent_session' = 'person',
  role: 'tech_lead' | 'developer' = 'tech_lead',
  id = 'usr_tess',
) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'person'
        ? { id, kind: 'person', display_name: 'Tess' }
        : { id: 'ses_agent_1', kind: 'agent_session', display_name: 'agent-1' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role,
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

const mountView = (run: SwarmRun = makeSwarmRun()) =>
  mount(SwarmRunView, {
    props: { run, decisions: sampleDecisions },
    global: {
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  })

describe('SwarmRunView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders the frame: header, left column, centre with banners and the board, right with steer', async () => {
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

    const wrapper = mountView()
    await flushPromises()

    // the centre: banners then the read-only board; no tabs anywhere
    expect(wrapper.get('[data-testid="swarm-centre"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-rejection-banner"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-board"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="swarm-tab-board"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="swarm-tab-recall"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="swarm-tab-overview"]').exists()).toBe(false)

    // the left column holds criteria and roster
    expect(wrapper.get('[data-testid="swarm-left"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-criteria"]').text()).toContain('Agent says: done')
    expect(wrapper.get('[data-testid="swarm-roster"]').text()).toContain(
      'role builder · locked · anthropic · claude-sonnet',
    )

    // the right column holds the decisions footnote
    expect(wrapper.get('[data-testid="swarm-right"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-decisions"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="swarm-decisions"]').text()).toContain(
      'The same card is in Inbox. The first answer wins.',
    )

    expect(wrapper.get('[data-testid="swarm-activity"]').text()).toContain('kroker')

    // steering goes through chips now
    await wrapper.get('[data-testid="swarm-steer-to-sess_01"]').trigger('click')
    await wrapper.get('[data-testid="swarm-steer-input"]').setValue('Focus on p95 latency')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(steerBody).toEqual({ text: 'Focus on p95 latency', agent: 'sess_01' })
    expect(wrapper.get('[data-testid="swarm-steer-status"]').text()).toBe('Delivered to swarm')
  })

  it('suppresses steer, cancel, and decision controls for agent principals (rule 15)', async () => {
    seedAuth('agent_session')
    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.find('[data-testid="swarm-steer"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="swarm-cancel-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="decision-option-approve"]').exists()).toBe(false)
  })

  it('approve merge posts the answer body and refreshes for a mapped tech lead (T2002)', async () => {
    seedAuth('person', 'tech_lead', 'usr_tess')
    const posts: Array<{ key: string | null; url: string; body: unknown }> = []
    server.use(
      http.post('*/api/v1/decisions/dec_merge_1/answer', async ({ request }) => {
        posts.push({
          key: request.headers.get('Idempotency-Key'),
          url: String(new URL(request.url)),
          body: await request.json(),
        })
        return HttpResponse.json({ ok: true })
      }),
    )
    const wrapper = mountView()
    await flushPromises()

    const approve = wrapper.get('[data-testid="swarm-approve-merge"]')
    expect(approve.text()).toBe('Approve merge')
    await approve.trigger('click')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({
      outcome: 'approve',
      decision_version: 1,
      thaw_tests: false,
    })
    expect(wrapper.emitted('refresh')).toHaveLength(1)
  })

  it('a developer outside waiting_on gets no approve button (T2002)', async () => {
    seedAuth('person', 'developer', 'usr_dana')
    const wrapper = mountView()
    await flushPromises()

    // the banner still reports the gate
    expect(wrapper.get('[data-testid="swarm-merge-gate-banner"]').text()).toContain(
      'Reached the merge gate',
    )
    expect(wrapper.find('[data-testid="swarm-approve-merge"]').exists()).toBe(false)
  })

  it('the board is read-only: no mutation buttons at all (T2002)', async () => {
    seedAuth('person', 'tech_lead', 'usr_tess')
    const wrapper = mountView()
    await flushPromises()

    const board = wrapper.get('[data-testid="swarm-board"]')
    expect(board.findAll('button')).toHaveLength(0)
    expect(wrapper.findAll('[data-testid^="task-pull-"]')).toHaveLength(0)
    expect(wrapper.findAll('[data-testid^="task-push-"]')).toHaveLength(0)
    expect(wrapper.findAll('[data-testid^="task-release-"]')).toHaveLength(0)
  })

  it('an active swarm is read again on a timer, an ended one is not (T2205)', async () => {
    vi.useFakeTimers()
    try {
      seedAuth('person', 'tech_lead', 'usr_tess')
      const live = mountView()
      await vi.advanceTimersByTimeAsync(3100)
      expect(live.emitted('poll')?.length ?? 0).toBeGreaterThan(0)
      // the board stays on screen while it is read again
      expect(live.find('[data-testid="swarm-board"]').exists()).toBe(true)
      live.unmount()

      const ended = mountView(makeSwarmRun({ outcome: 'completed', state: 'merged' }))
      await vi.advanceTimersByTimeAsync(10_000)
      expect(ended.emitted('poll')).toBeUndefined()
      ended.unmount()
    } finally {
      vi.useRealTimers()
    }
  })
})
