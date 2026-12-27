import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import LabView from './LabView.vue'

// T2106 RED: the lab frame (v14 §17; FR-LAB-001, FR-X-018). The h1 and lede,
// the view-as switch, the registry note, the finalist banner with its inbox
// link, the tabs, and the quiet degradation of a failed read.

const server = useMswServer()

function makeRouter() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lab', component: LabView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/brain', component: { template: '<div />' } },
    ],
  })
  void router.push('/lab')
  return router
}

async function seedPerson() {
  const auth = useAuthStore()
  await auth.loadMe()
}

describe('LabView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders finalist banner, experiments table, and AS-LAB-01 View as agent toggle', async () => {
    await seedPerson()
    const router = makeRouter()
    await router.isReady()

    const wrapper = mount(LabView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.find('[data-testid="lab-finalist-banner"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="lab-experiments-table"]').exists()).toBe(true)

    // Switch to View as: An agent session (AS-LAB-01)
    await wrapper.get('[data-testid="lab-view-as-agent"]').trigger('click')
    expect(wrapper.find('[data-testid="lab-finalist-banner"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="lab-hidden-exp_01h9x118"]').text()).toBe('hidden')
    expect(wrapper.get('[data-testid="lab-gap-exp_01h9x118"]').text()).toBe('—')

    // Case sets: Hidden shows "Not visible to agents."
    await wrapper.get('[data-testid="lab-tab-case-sets"]').trigger('click')
    expect(wrapper.get('[data-testid="hidden-case-set-notice"]').text()).toBe(
      'Not visible to agents.',
    )
  })

  it('highlights Gap > 0.08 in person view and renders 5 island columns', async () => {
    server.use(
      http.get('*/data/v1/lab/experiments', () =>
        HttpResponse.json({
          items: [
            {
              id: 'exp_highgap',
              change: 'x-999 - overfit test',
              island: 'build',
              author: 'ses_01',
              status: 'scored',
              validation: 0.92,
              hidden: 0.78,
              gap: 0.14,
              flag_count: 0,
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )

    await seedPerson()
    const router = makeRouter()
    await router.isReady()

    const wrapper = mount(LabView, { global: { plugins: [router] } })
    await flushPromises()

    const gapCell = wrapper.get('[data-testid="lab-gap-exp_highgap"]')
    expect(gapCell.text()).toBe('0.14')
    expect(gapCell.classes()).toContain('is-high-gap')

    await wrapper.get('[data-testid="lab-tab-islands"]').trigger('click')
    for (const col of ['review', 'planning', 'build', 'research', 'design']) {
      expect(wrapper.find(`[data-testid="island-col-${col}"]`).exists()).toBe(true)
    }
  })

  it('forces agent view and hides judging controls for agent principals (Rule 15)', async () => {
    const auth = useAuthStore()
    auth.status = 'authenticated'
    auth.me = {
      principal: { id: 'ses_agent', kind: 'agent_session', display_name: 'Agent' },
      projects: [
        {
          project: { id: 'prj_billing', name: 'Billing', colour: 'var(--accent)' },
          description: '',
          role: 'developer',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    }
    const router = makeRouter()
    await router.isReady()

    const wrapper = mount(LabView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.find('[data-testid="lab-view-as-person"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="lab-finalist-banner"]').exists()).toBe(false)
  })

  it('the frame reads the h1, the lede, the registry note and the view-as pills', async () => {
    await seedPerson()
    const router = makeRouter()
    await router.isReady()
    const w = mount(LabView, { global: { plugins: [router] } })
    await flushPromises()

    expect(w.get('h1').text()).toBe('Lab')
    expect(w.get('[data-testid="lab-lede"]').text()).toBe(
      'How the factory improves itself. Agents propose and build experiments; Kroker gates, evaluates and records them; a person approves which finalists run on the hidden set. Only the hidden score publishes a new version.',
    )
    expect(w.get('[data-testid="lab-registry-note"]').text()).toBe(
      'Kroker SDLC bench · registry written only by Kroker',
    )
    expect(w.get('[data-testid="lab-view-as-person"]').text()).toBe('You · DRI')
    expect(w.get('[data-testid="lab-view-as-person"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="lab-view-as-agent"]').text()).toBe('An agent session')
    expect(w.get('[data-testid="lab-view-as-agent"]').attributes('aria-pressed')).toBe('false')

    const tabs = w.findAll('[role="tab"]')
    expect(tabs.map((t) => t.text())).toEqual([
      'Experiments',
      'Islands and lineage',
      'Case sets',
      'Lab rules',
      'Lab health',
    ])
    expect(tabs[0].attributes('aria-selected')).toBe('true')
  })

  it('the finalist banner reads the waiting line with its inbox link and flips with the view', async () => {
    await seedPerson()
    server.use(
      http.get('*/data/v1/lab/finalists', () =>
        HttpResponse.json({
          items: [
            {
              experiment: {
                id: 'exp_ok',
                change: 'x-140 - the approved one',
                island: 'build',
              },
              validation: 0.6,
              approval: 'approved',
            },
            {
              experiment: {
                id: 'exp_wait',
                change: 'x-121 - retrieve the gate checklist',
                island: 'review',
              },
              validation: 0.7,
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )
    const router = makeRouter()
    await router.isReady()
    const w = mount(LabView, { global: { plugins: [router] } })
    await flushPromises()

    const banner = w.get('[data-testid="lab-finalist-banner"]')
    expect(banner.text()).toContain('1 finalist waits on the DRI today: x-121.')
    const link = banner.findAll('a').find((a) => a.text() === 'Review in Inbox →')
    expect(link?.attributes('href')).toBe('/inbox')

    await w.get('[data-testid="lab-view-as-agent"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="lab-finalist-banner"]').exists()).toBe(false)
    await w.get('[data-testid="lab-view-as-person"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-finalist-banner"]').exists()).toBe(true)

    server.use(
      http.get('*/data/v1/lab/finalists', () =>
        HttpResponse.json({
          items: [
            {
              experiment: { id: 'exp_ok', change: 'x-140 - the approved one', island: 'build' },
              validation: 0.6,
              approval: 'approved',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )
    const calm = await (async () => {
      const r = makeRouter()
      await r.isReady()
      return mount(LabView, { global: { plugins: [r] } })
    })()
    await flushPromises()
    expect(calm.find('[data-testid="lab-finalist-banner"]').exists()).toBe(false)
  })

  it('a failed lab read does not blank the other reads', async () => {
    await seedPerson()
    server.use(
      http.get('*/data/v1/lab/finalists', () => HttpResponse.error()),
      http.get('*/data/v1/lab/experiments', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
    )
    const router = makeRouter()
    await router.isReady()
    const w = mount(LabView, { global: { plugins: [router] } })
    await flushPromises()
    expect(w.find('[data-testid="lab-experiments-empty"]').exists()).toBe(true)
    expect(w.find('[data-testid="lab-finalist-banner"]').exists()).toBe(false)

    server.use(
      http.get('*/data/v1/lab/finalists', () =>
        HttpResponse.json({
          items: [
            {
              experiment: { id: 'exp_wait', change: 'x-121 - waiting', island: 'review' },
              validation: 0.7,
            },
          ],
          page: { next_cursor: null },
        }),
      ),
      http.get('*/data/v1/lab/experiments', () =>
        HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 }),
      ),
    )
    const router2 = makeRouter()
    await router2.isReady()
    const w2 = mount(LabView, { global: { plugins: [router2] } })
    await flushPromises()
    expect(w2.find('[data-testid="lab-finalist-banner"]').exists()).toBe(true)
    expect(w2.find('[data-testid="lab-experiments-error"]').exists()).toBe(true)
  })
})
