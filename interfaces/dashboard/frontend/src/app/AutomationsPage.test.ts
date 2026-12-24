import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../api/msw.node'
import { useAuthStore } from './auth.store'
import AutomationsView from '../features/automations/AutomationsView.vue'
import AutomationsPage from './AutomationsPage.vue'

// T2105 RED: the automations entry (v14 §10.1). The new page composes the
// automations view with the builder through a slot; the button gates on
// canJudge and works only with the builder present.

const server = useMswServer()

let automationReads = 0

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
    http.get('*/api/v1/automations', () => {
      automationReads += 1
      return HttpResponse.json({ items: [], next_cursor: null })
    }),
    http.get('*/api/v1/automation-templates', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/api/v1/agents', () => HttpResponse.json({ items: [], next_cursor: null })),
    http.get('*/api/v1/harnesses', () => HttpResponse.json({ items: [], next_cursor: null })),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = 'prj_billing'
  return auth
}

function makeRouter(initial = '/automations') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/automations', component: AutomationsPage },
      { path: '/factory', component: { template: '<div />' } },
    ],
  })
  void router.push(initial)
  return router
}

async function mountPage() {
  const router = makeRouter()
  await router.isReady()
  const w = mount(AutomationsPage, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('AutomationsPage (T2105)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    automationReads = 0
  })

  it('the page renders the automations view and the builder button opens the overlay', async () => {
    await signIn()
    const { w } = await mountPage()
    expect(w.get('[data-testid="automations-lede"]').exists()).toBe(true)
    expect(w.get('[data-testid="new-automation"]').text()).toContain('+ New automation')
    await w.get('[data-testid="new-automation"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-builder-modal"]').exists()).toBe(true)
    expect(w.get('[data-testid="builder-title"]').text()).toBe('New automation')
  })

  it('on created the list re-reads and the overlay closes', async () => {
    await signIn()
    const { w } = await mountPage()
    const before = automationReads
    await w.get('[data-testid="new-automation"]').trigger('click')
    await flushPromises()
    // The builder is driven elsewhere; here the created event is what the
    // page reacts to, so emulate a creation by closing through the emitted
    // contract of the modal.
    const modal = w.findComponent({ name: 'AgentBuilderModal' })
    expect(modal.exists()).toBe(true)
    await (modal.vm as unknown as { $emit: (e: string) => void }).$emit('created', {
      agentId: 'agt_1',
      name: 'night-watch',
    })
    await flushPromises()
    expect(automationReads).toBeGreaterThan(before)
    expect(w.find('[data-testid="agent-builder-modal"]').exists()).toBe(false)
  })

  it('a non-judge sees the button disabled', async () => {
    await signIn('agent_session')
    const { w } = await mountPage()
    expect(w.get('[data-testid="new-automation"]').attributes('disabled')).toBeDefined()
    await w.get('[data-testid="new-automation"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="agent-builder-modal"]').exists()).toBe(false)
  })

  it('without the slot the automations view keeps the button disabled', async () => {
    await signIn()
    const router = makeRouter()
    await router.isReady()
    const w = mount(AutomationsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(w.get('[data-testid="new-automation"]').attributes('disabled')).toBeDefined()
    await w.get('[data-testid="new-automation"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="agent-builder-modal"]').exists()).toBe(false)
  })
})
