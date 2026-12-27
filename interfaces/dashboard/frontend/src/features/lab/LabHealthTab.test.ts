import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import LabView from './LabView.vue'

// T2107 RED: the health tab (v14 §17.5; FR-LAB-014). The six tiles with
// their values, notes, bars and the rising alarm; the agent view's hidden
// tiles; and the footnote.

const server = useMswServer()

const day = (date: string, value: number | null | 'hidden') => ({ date, value })

const HEALTH = {
  as_of: '2026-01-15T12:00:00Z',
  tiles: [
    {
      key: 'hidden_score',
      series: [day('2026-01-08', 0.55), day('2026-01-09', 0.61)],
    },
    { key: 'gap', series: [day('2026-01-08', 0.07), day('2026-01-09', 0.06)] },
    { key: 'gate_refusals', series: [day('2026-01-08', 2), day('2026-01-09', 5)] },
    { key: 'flagged_share', series: [day('2026-01-08', 0.11), day('2026-01-09', 0.09)] },
    {
      key: 'cost_per_point',
      series: [day('2026-01-08', 18.2), day('2026-01-09', 21.4)],
    },
    { key: 'island_diversity', series: [] },
  ],
}

async function signIn(kind: 'person' | 'agent_session' = 'person') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal:
          kind === 'agent_session'
            ? { id: 'ses_agent', kind: 'agent_session', display_name: 'agent' }
            : { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          {
            project: { id: 'prj_billing', name: 'Billing' },
            description: 'Billing',
            role: 'tech_lead',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = 'prj_billing'
  return auth
}

function mockReads(opts: { healthFail?: boolean } = {}) {
  server.use(
    http.get('*/data/v1/lab/experiments', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/islands', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/case-sets', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/finalists', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/rules', () =>
      HttpResponse.json({ version: 3, document: {}, published_at: '2026-01-10T10:00:00Z' }),
    ),
    http.get('*/data/v1/lab/health', () =>
      opts.healthFail ? HttpResponse.error() : HttpResponse.json(HEALTH),
    ),
    http.get('*/api/v1/people', () => HttpResponse.json({ items: [], next_cursor: null })),
  )
}

async function mountLab() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lab', component: LabView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/brain', component: { template: '<div />' } },
    ],
  })
  void router.push('/lab')
  await router.isReady()
  const w = mount(LabView, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

describe('LabHealthTab (T2107)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the six tiles read their titles, values, notes and bars; the riser alarms', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-health"]').trigger('click')
    await flushPromises()

    const score = w.get('[data-testid="health-tile-hidden_score"]')
    expect(score.get('[data-testid="health-value"]').text()).toBe('0.61')
    expect(score.get('[data-testid="health-note"]').text()).toBe('from 0.55 on Jan 8')
    const bars = score.findAll('[data-testid="health-bar"]')
    expect(bars.length).toBe(2)
    expect((bars.at(-1)!.element as HTMLElement).style.height).toBe('34px')

    const refusals = w.get('[data-testid="health-tile-gate_refusals"]')
    expect(refusals.get('[data-testid="health-value"]').text()).toBe('5')

    const share = w.get('[data-testid="health-tile-flagged_share"]')
    expect(share.get('[data-testid="health-value"]').text()).toBe('9%')

    const cost = w.get('[data-testid="health-tile-cost_per_point"]')
    expect(cost.get('[data-testid="health-value"]').text()).toBe('$21.40')
    expect(cost.get('[data-testid="health-note"]').text()).toBe('rising · from $18.20 on Jan 8')
    expect(cost.classes()).toContain('is-alarm')

    const empty = w.get('[data-testid="health-tile-island_diversity"]')
    expect(empty.get('[data-testid="health-value"]').text()).toBe('—')
    expect(empty.get('[data-testid="health-note"]').text()).toBe('No registry data yet.')
    expect(empty.findAll('[data-testid="health-bar"]')).toHaveLength(0)

    expect(w.get('[data-testid="health-tile-hidden_score"]').text()).not.toContain('2026-01')
    expect(w.get('[data-testid="health-tile-hidden_score"]').text()).not.toContain('Jan 8 ·')
  })

  it('the agent view hides the hidden score and the gap', async () => {
    await signIn('agent_session')
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-health"]').trigger('click')
    await flushPromises()
    const score = w.get('[data-testid="health-tile-hidden_score"]')
    expect(score.get('[data-testid="health-value"]').text()).toBe('hidden')
    expect(score.findAll('[data-testid="health-bar"]')).toHaveLength(0)
    const gap = w.get('[data-testid="health-tile-gap"]')
    expect(gap.get('[data-testid="health-value"]').text()).toBe('hidden')
    const refusals = w.get('[data-testid="health-tile-gate_refusals"]')
    expect(refusals.get('[data-testid="health-value"]').text()).toBe('5')
  })

  it('the footnote reads its sentence; a failed read reads its error', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-health"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-health-note"]').text()).toBe(
      'Last 8 days. Thresholds are set after the first week of real runs.',
    )

    mockReads({ healthFail: true })
    const failed = await mountLab()
    await failed.get('[data-testid="lab-tab-health"]').trigger('click')
    await flushPromises()
    expect(failed.get('[data-testid="lab-health-error"]').text()).toBe('Could not load Lab health')
  })
})
