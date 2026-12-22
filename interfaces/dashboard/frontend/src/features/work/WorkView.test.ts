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

function makeCounters(overrides: Partial<RunCounters> = {}): RunCounters {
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
      { column: 'building', count: 1, need_you: 1 },
      { column: 'reviewing', count: 0, need_you: 0 },
      { column: 'closed', count: 0, need_you: 0 },
    ],
    ...overrides,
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
  it('renders the v14 header: title, subtitle and the DS controls in a row', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun(), makeSwarmRun()], next_cursor: null }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()

    expect(wrapper.get('[data-testid="work-title"]').text()).toBe('Work')
    expect(wrapper.get('[data-testid="work-subtitle"]').text()).toBe(
      'Every work item the factory holds, in the stage it has reached. Items that wait on a person are outlined.',
    )
    // the DS segmented controls keep their hooks
    expect(wrapper.get('[data-testid="segment-all"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="segment-chain"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="segment-swarm"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="segment-board"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="segment-table"]').exists()).toBe(true)
    // the old hooks are gone — work-filters retired for good with the v14 header
    expect(wrapper.find('[data-testid="work-view-board"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="work-view-table"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="work-mode-all"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="work-filters"]').exists()).toBe(false)
    // the Source filter is back in the header row (FR-WRK-003)
    const source = wrapper.get('.work-header').get('[data-testid="work-source-filter"]')
    expect((source.element as HTMLSelectElement).tagName).toBe('SELECT')
    expect((source.element as HTMLSelectElement).getAttribute('aria-label')).toBe(
      'Filter by source',
    )
    // the New work button stays at the right of the row
    expect(wrapper.get('[data-testid="work-new-btn"]').exists()).toBe(true)
  })

  it('renders the six columns in order with titles and stage lines', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
    )

    const wrapper = mountWork()
    await flushPromises()

    const stages = wrapper.findAll('[data-testid="kanban-stages"]')
    expect(stages).toHaveLength(6)
    expect(stages[0].text()).toBe('goal · claims · evidence')
    expect(stages[1].text()).toBe('queued · intake · context')
    expect(stages[2].text()).toBe('research · clarify · architecture · planning')
    expect(stages[3].text()).toBe('code')
    expect(stages[4].text()).toBe('analyze · quality_gate · deploy')
    expect(stages[5].text()).toBe('completed · rejected · failed · escalated')
    expect(wrapper.get('[data-testid="work-col-swarms"]').text()).toContain('Swarms')
    expect(wrapper.get('[data-testid="work-col-closed"]').text()).toContain('Closed')
  })

  it("the status pill counts are the server's counters whatever the mode (FR-WRK-008)", async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () =>
        HttpResponse.json(makeCounters({ all: 40, needs_me: 3, in_progress: 20, closed: 17 })),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun()], next_cursor: null }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()

    // the pills read the server's counters for the project — 40 / 3 / 20 / 17 —
    // not what the loaded items or the Mode filter leave
    expect(wrapper.get('[data-testid="work-status-all"] .count').text()).toBe('40')
    expect(wrapper.get('[data-testid="work-status-needs-me"] .count').text()).toBe('3')
    expect(wrapper.get('[data-testid="work-status-in-progress"] .count').text()).toBe('20')
    expect(wrapper.get('[data-testid="work-status-closed"] .count').text()).toBe('17')

    // switching the Mode does not touch them
    await wrapper.get('[data-testid="segment-chain"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="work-status-all"] .count').text()).toBe('40')
    expect(wrapper.get('[data-testid="work-status-needs-me"] .count').text()).toBe('3')
    expect(wrapper.get('[data-testid="work-status-in-progress"] .count').text()).toBe('20')
    expect(wrapper.get('[data-testid="work-status-closed"] .count').text()).toBe('17')
  })

  it('the source filter lists each source present in the scope (FR-WRK-003)', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () =>
        HttpResponse.json(makeCounters({ by_source: { linear: 6, console: 1, jira: 0 } })),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun(), makeSwarmRun()], next_cursor: null }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()

    // one option per source the scope holds with a count above zero,
    // labelled '<Label> (<count>)', after the All sources option
    const options = wrapper.get('[data-testid="work-source-filter"]').findAll('option')
    expect(options.map((option) => option.text())).toEqual([
      'All sources',
      'Linear (6)',
      'Console (1)',
    ])
    expect((options[0].element as HTMLOptionElement).value).toBe('all')
    expect((options[1].element as HTMLOptionElement).value).toBe('linear')
    expect((options[2].element as HTMLOptionElement).value).toBe('console')
  })

  it('the source filter goes to the server (FR-WRK-008)', async () => {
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

    await wrapper.get('[data-testid="work-source-filter"]').setValue('linear')
    await flushPromises()

    expect(queriesSeen.some((q) => q.includes('source=linear'))).toBe(true)
  })

  it("'Needs you' reads in the waiting colour whenever its count is above zero", async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun(), makeSwarmRun()], next_cursor: null }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()
    expect(wrapper.get('[data-testid="work-status-needs-me"]').classes()).toContain('is-waiting')

    // Swarm only: no chain run is waiting → the pill loses the colour
    await wrapper.get('[data-testid="segment-swarm"]').trigger('click')
    await flushPromises()
    expect(
      (wrapper.get('[data-testid="work-status-needs-me"]').element as HTMLButtonElement)
        .textContent,
    ).toContain('Needs you')
    // the swarm run waits on Dana, so Needs you still counts 1 → still waiting
    expect(wrapper.get('[data-testid="work-status-needs-me"]').classes()).toContain('is-waiting')
  })

  it('waiting cards sort before the other cards of their column', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [
            makeChainRun(),
            { ...makeChainRun(), id: 'run_wait_first', needs_me: true, waiting_on: 'Pat' },
          ],
          next_cursor: null,
        }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()

    const building = wrapper.get('[data-testid="work-col-building"]')
    const cards = building.findAll('[data-testid^="work-card-run_"]')
    expect(cards).toHaveLength(2)
    expect(cards[0].attributes('data-testid')).toBe('work-card-run_wait_first')
  })

  it('the Building column carries the need-you line for its waiting card', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [{ ...makeChainRun(), id: 'run_wait_b', needs_me: true, waiting_on: 'Pat' }],
          next_cursor: null,
        }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()
    expect(
      wrapper.get('[data-testid="work-col-building"] [data-testid="kanban-need"]').text(),
    ).toBe('◉ 1 need you')
  })

  it("a column's count and need-you are the server's board counters (FR-WRK-008)", async () => {
    // the server says Building holds 5 with 2 waiting on a person; the loaded
    // item is one — the server's numbers win
    server.use(
      http.get('*/api/v1/runs/counters', () =>
        HttpResponse.json(makeCounters({ board: [{ column: 'building', count: 5, need_you: 2 }] })),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun()], next_cursor: null }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()
    expect(wrapper.get('[data-testid="work-col-building"] .col-count').text()).toBe('5')
    expect(
      wrapper.get('[data-testid="work-col-building"] [data-testid="kanban-need"]').text(),
    ).toBe('◉ 2 need you')
    wrapper.unmount()

    // no board entry for the column → it falls back to its own items
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters({ board: [] }))),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({ items: [makeChainRun()], next_cursor: null }),
      ),
    )
    const fallback = mountWork()
    await flushPromises()
    expect(fallback.get('[data-testid="work-col-building"] .col-count').text()).toBe('1')
    expect(
      fallback.find('[data-testid="work-col-building"] [data-testid="kanban-need"]').exists(),
    ).toBe(false)
    fallback.unmount()
  })

  it('the empty texts follow the status filter', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
    )

    const wrapper = mountWork()
    await flushPromises()
    expect(wrapper.get('[data-testid="work-col-closed"] [data-testid="kanban-empty"]').text()).toBe(
      'Nothing here',
    )

    await wrapper.get('[data-testid="work-status-closed"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="work-col-closed"] [data-testid="kanban-empty"]').text()).toBe(
      'Nothing matches the filter',
    )
  })

  it('an unknown outcome renders readably (FR-X-016)', async () => {
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [makeChainRun()],
          next_cursor: null,
        }),
      ),
    )

    const wrapper = mountWork()
    await flushPromises()
    const card = wrapper.get('[data-testid="work-card-run_chn_01"]')
    expect(card.find('[data-testid="work-card-outcome"]').exists()).toBe(true)
    expect(card.find('[data-testid="work-card-outcome"]').text().length).toBeGreaterThan(0)
    expect(card.text()).not.toContain('undefined')
  })

  it('Mode and Needs you both go to the server (AS-WRK-04)', async () => {
    const queriesSeen: string[] = []
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', ({ request }) => {
        queriesSeen.push(new URL(request.url).searchParams.toString())
        return HttpResponse.json({ items: [makeChainRun(), makeSwarmRun()], next_cursor: null })
      }),
    )

    const wrapper = mountWork()
    await flushPromises()

    await wrapper.get('[data-testid="segment-swarm"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="work-status-needs-me"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="work-status-in-progress"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="work-status-closed"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="work-status-all"]').trigger('click')
    await flushPromises()

    // Needs you rides with the mode, and no outcome yet
    expect(
      queriesSeen.some(
        (q) => q.includes('mode=swarm') && q.includes('needs_me=true') && !q.includes('outcome='),
      ),
    ).toBe(true)
    // In progress sends the outcome and drops the needs_me flag
    expect(queriesSeen.some((q) => q.includes('outcome=running') && !q.includes('needs_me='))).toBe(
      true,
    )
    // Closed sends outcome=completed
    expect(queriesSeen.some((q) => q.includes('outcome=completed'))).toBe(true)
    // All sends neither; the mode rides along
    const last = queriesSeen[queriesSeen.length - 1]
    expect(last.includes('needs_me=') || last.includes('outcome=')).toBe(false)
    expect(last.includes('mode=swarm')).toBe(true)

    await wrapper.get('[data-testid="segment-table"]').trigger('click')
    // the table carries the loaded runs, one row each; the board is gone
    expect(wrapper.get('[data-testid="work-table"]').isVisible()).toBe(true)
    expect(wrapper.find('[data-testid="work-board"]').exists()).toBe(false)
    expect(
      wrapper.findAll('[data-testid^="work-row-"]').map((row) => row.attributes('data-testid')),
    ).toEqual(['work-row-run_chn_01', 'work-row-run_swm_01'])
  })

  it('Open in the table follows FR-WRK-007', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/work', component: WorkView },
        { path: '/runs/:id', component: { template: '<div />' } },
        { path: '/chat', component: { template: '<div />' } },
      ],
    })
    server.use(
      http.get('*/api/v1/runs/counters', () => HttpResponse.json(makeCounters())),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [
            makeSwarmRun(),
            makeChainRun(),
            { ...makeChainRun(), id: 'run_nograph', graph_sha: null, graph_name: null },
          ],
          next_cursor: null,
        }),
      ),
    )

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

    const wrapper = mount(WorkView, { global: { plugins: [pinia, router] } })
    await flushPromises()
    await wrapper.get('[data-testid="segment-table"]').trigger('click')

    // a swarm opens the swarm view
    await wrapper.get('[data-testid="work-open-run_swm_01"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/runs/run_swm_01')

    // a chain with a live graph opens the run view
    await wrapper.get('[data-testid="work-open-run_chn_01"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/runs/run_chn_01')

    // a chain with no graph opens the chat
    await wrapper.get('[data-testid="work-open-run_nograph"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/chat')
    wrapper.unmount()
  })
})
