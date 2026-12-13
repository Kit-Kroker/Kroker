import { describe, expect, it, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import FactoryView from './FactoryView.vue'

const server = useMswServer()

function makeRouter(initial = '/factory') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/factory', component: FactoryView },
      { path: '/graphs', component: { template: '<div />' } },
      { path: '/compare', component: { template: '<div />' } },
      { path: '/interfaces', component: { template: '<div />' } },
    ],
  })
  void router.push(initial)
  return router
}

async function signInAs(kind: 'person' | 'agent_session') {
  const auth = useAuthStore()
  if (kind === 'agent_session') {
    server.use(
      http.get('*/me', () =>
        HttpResponse.json({
          principal: { id: 'ses_test', kind: 'agent_session', display_name: 'Agent Session' },
          projects: [{ project: { id: 'prj_billing', name: 'Billing' }, role: 'developer' }],
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
    )
  }
  await auth.loadMe()
}

describe('FactoryView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders pipeline phases, draft strip, and step remove refusal on fixed/required steps', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=pipeline')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="factory-pipeline-tab"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-understand"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-design"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-build"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-ship"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="pipeline-change-strip"]').text()).toContain('Draft')

    await wrapper.get('[data-testid="step-architecture"]').trigger('click')
    await wrapper.get('[data-testid="step-remove-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="step-remove-error"]').text()).toContain(
      'Plan needs its output',
    )
  })

  it('renders Agents tab with layered config and read-only dry run', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=agents')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="factory-agents-tab"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="agent-config-table"]').exists()).toBe(true)

    await wrapper.get('[data-testid="agent-dry-run-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="agent-dry-run-results"]').exists()).toBe(true)
  })

  it('renders Harnesses tab with containment status', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=harnesses')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="harnesses-table"]').text()).toContain(
      'Refused under strict containment',
    )
  })

  it('suppresses mutating/judging controls for agent principals (Rule 15)', async () => {
    await signInAs('agent_session')
    const router = makeRouter('/factory?tab=pipeline')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="new-pipeline-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="draft-publish-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="step-remove-btn"]').exists()).toBe(false)
  })
})
