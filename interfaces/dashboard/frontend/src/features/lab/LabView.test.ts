import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import LabView from './LabView.vue'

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
      http.get('*/lab/experiments', () =>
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
})
