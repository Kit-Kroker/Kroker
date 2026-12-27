import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import LabView from './LabView.vue'

// T2107 RED: the case sets tab (v14 §17.3; FR-LAB-012). The three cards in
// their fixed order with counts, who, rule and body; the hidden card's
// notice; the agent view without the refresh date; and the quiet footnote.

const server = useMswServer()

const CASE_SETS = {
  items: [
    { id: 'cs_hidden', tier: 'hidden', hidden_count: 18, hidden_refreshed_on: '2026-12-01' },
    {
      id: 'cs_validation',
      tier: 'validation',
      bucket: 'lab-validation-bucket',
      metadata: { cases: '24' },
    },
    { id: 'cs_dev', tier: 'dev', bucket: 'lab-dev-bucket', metadata: {} },
  ],
  page: { next_cursor: null },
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

function mockReads(opts: { caseSetsFail?: boolean } = {}) {
  server.use(
    http.get('*/data/v1/lab/experiments', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/islands', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/case-sets', () =>
      opts.caseSetsFail ? HttpResponse.error() : HttpResponse.json(CASE_SETS),
    ),
    http.get('*/data/v1/lab/finalists', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/rules', () =>
      HttpResponse.json({ version: 3, document: {}, published_at: '2026-01-10T10:00:00Z' }),
    ),
    http.get('*/data/v1/lab/health', () =>
      HttpResponse.json({ as_of: '2026-01-15T12:00:00Z', tiles: [] }),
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

describe('LabCaseSetsTab (T2107)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the three cards read their names, counts, who, rule and body in order', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-case-sets"]').trigger('click')
    await flushPromises()

    const dev = w.get('[data-testid="case-set-dev"]')
    expect(dev.text()).toContain('Dev')
    expect(dev.text()).toContain('Open to agents')
    expect(dev.text()).toContain('No run limit')
    expect(dev.text()).toContain('Agents read the cases and run them as often as they like.')

    const validation = w.get('[data-testid="case-set-validation"]')
    expect(validation.text()).toContain('Validation')
    expect(validation.text()).toContain('24 cases')
    expect(validation.text()).toContain('A daily run quota per experiment')
    expect(validation.text()).toContain(
      'Cases are visible; each run spends quota only after the anti-gaming gates pass.',
    )

    const hidden = w.get('[data-testid="case-set-hidden"]')
    expect(hidden.text()).toContain('Hidden')
    expect(hidden.text()).toContain('18 templates')
    expect(hidden.text()).toContain('Never shown to agents')
    expect(hidden.text()).toContain('Kroker runs it on approved finalists')
    expect(w.get('[data-testid="hidden-case-set-notice"]').text()).toContain(
      'Contents stay in the system zone and are not shown here. New values are generated for every run; seeds are logged so any run can be repeated. Last refreshed Dec 1.',
    )
  })

  it('the agent view reads the short notice and drops the refresh date', async () => {
    await signIn('agent_session')
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-case-sets"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="hidden-case-set-notice"]').text()).toBe('Not visible to agents.')
    expect(w.get('[data-testid="lab-case-sets-tab"]').text()).not.toContain('Dec 1')
  })

  it('the footnote reads its sentence and no bucket or metadata leaks', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-case-sets"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-case-sets-note"]').text()).toBe(
      'The hidden set lives with the hidden evaluator in the system zone. It writes only aggregates to the registry, so no case text reaches Brain, logs or this screen.',
    )
    const text = w.get('[data-testid="lab-case-sets-tab"]').text()
    expect(text).not.toContain('lab-dev-bucket')
    expect(text).not.toContain('lab-validation-bucket')
  })

  it('a failed case-sets read reads its error', async () => {
    await signIn()
    mockReads({ caseSetsFail: true })
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-case-sets"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-case-sets-error"]').text()).toBe('Could not load the case sets')
  })
})
