import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { components } from '../../api/generated/control-plane/schema'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import WorkView from './WorkView.vue'

type RunCard = components['schemas']['RunCard']
type RunCounters = components['schemas']['RunCounters']

const server = useMswServer()

function makeCounters(): RunCounters {
  return {
    all: 2,
    needs_me: 1,
    in_progress: 2,
    closed: 0,
    by_outcome: { running: 2 },
    by_mode: { chain: 1, swarm: 1 },
    by_source: { linear: 1, console: 1 },
    board: [
      { column: 'swarms', count: 1, need_you: 1 },
      { column: 'triage', count: 0, need_you: 0 },
      { column: 'planning', count: 0, need_you: 0 },
      { column: 'building', count: 1, need_you: 0 },
      { column: 'reviewing', count: 0, need_you: 0 },
      { column: 'closed', count: 0, need_you: 0 },
    ],
  }
}

function makeChainRun(): RunCard {
  return {
    id: 'run_chn_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: 'ENG-412',
    title: 'Fix tax rounding',
    where: ['code'],
    graph_sha: 'a'.repeat(40),
    graph_name: 'default',
    started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 125,
    cost_usd: null,
    budget_usd: 10,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
  }
}

function makeSwarmRun(): RunCard {
  return {
    id: 'run_swm_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'swarm',
    source: 'console',
    outcome: 'running',
    external_reference: null,
    title: 'Harden webhook auth',
    where: ['build'],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 90,
    cost_usd: 2.5,
    budget_usd: 20,
    needs_me: true,
    waiting_on: 'Dana',
    rerun_of: null,
    criteria_verified: 1,
    criteria_total: 3,
    claims_used: 2,
    claims_max: 20,
    agents_active: 2,
  }
}

function mountWork() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
        description: 'Billing',
        role: 'tech_lead',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  auth.selectedProjectId = 'prj_billing_01'

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/work', component: WorkView },
      { path: '/runs/:id', component: { template: '<div />' } },
      { path: '/chat', component: { template: '<div />' } },
    ],
  })

  return mount(WorkView, { global: { plugins: [pinia, router] } })
}

describe('WorkView', () => {
  it('renders 6 Board columns in order and shows unpriced for null cost_usd', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun(), makeSwarmRun()], next_cursor: null }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()

    const cols = wrapper.findAll('.board-column')
    expect(cols).toHaveLength(6)
    expect(cols[0].text()).toContain('Swarms (1)')
    expect(cols[0].text()).toContain('◉ 1 need you')
    expect(cols[3].text()).toContain('Building (1)')
    expect(wrapper.get('[data-testid="work-card-run_chn_01"]').text()).toContain('unpriced')
    expect(wrapper.get('[data-testid="work-card-run_chn_01"]').text()).toContain('ENG-412')
  })

  it('applies mode, needs_me, and source filters and switches to Table view', async () => {
    const queriesSeen: string[] = []
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', ({ request }) => {
        queriesSeen.push(new URL(request.url).searchParams.toString())
        return HttpResponse.json({ items: [makeChainRun()], next_cursor: null })
      }),
    )

    const wrapper = mountWork()
    await flushPromises()

    await wrapper.get('[data-testid="work-mode-swarm"]').trigger('click')
    await wrapper.get('[data-testid="work-status-needs-me"]').trigger('click')
    await wrapper.get('[data-testid="work-source-filter"]').setValue('linear')
    await flushPromises()

    expect(
      queriesSeen.some(
        (q) =>
          q.includes('mode=swarm') && q.includes('needs_me=true') && q.includes('source=linear'),
      ),
    ).toBe(true)

    await wrapper.get('[data-testid="work-view-table"]').trigger('click')
    const headers = wrapper.findAll('.work-table th').map((th) => th.text())
    expect(headers).toEqual([
      'Run',
      'Work item',
      'Graph',
      'Arm',
      'Outcome',
      'Where / reason',
      'Cost',
      'Elapsed',
      'Open',
    ])
  })
})
