import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import SettingsView from './SettingsView.vue'

const server = useMswServer()

function makeRouter(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/settings/:section?', component: SettingsView }],
  })
  void router.push(path)
  return router
}

describe('Settings Connections, Access, Models & Budgets', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders Connected resources, Tool access & routing, Integrations, Models & keys, and Budgets', async () => {
    const auth = useAuthStore()
    await auth.loadMe()

    for (const [section, testId] of [
      ['connected-resources', 'settings-connected-resources'],
      ['tool-access', 'settings-tool-access'],
      ['integrations', 'settings-integrations'],
      ['models-keys', 'settings-models-keys'],
      ['budgets', 'settings-budgets'],
    ] as const) {
      const router = makeRouter(`/settings/${section}`)
      await router.isReady()
      const wrapper = mount(SettingsView, { global: { plugins: [router] } })
      await flushPromises()
      expect(wrapper.find(`[data-testid="${testId}"]`).exists()).toBe(true)
    }
  })

  it('suppresses mutating controls for agent principals (Rule 15)', async () => {
    server.use(
      http.get('*/me', () =>
        HttpResponse.json({
          principal: { id: 'ses_agent', kind: 'agent_session', display_name: 'Agent' },
          projects: [{ project: { id: 'prj_billing', name: 'Billing' }, role: 'owner' }],
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
    )
    const auth = useAuthStore()
    await auth.loadMe()

    const router = makeRouter('/settings/integrations')
    await router.isReady()
    const wrapper = mount(SettingsView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.find('[data-testid="settings-integrations"]').exists()).toBe(true)
    expect(wrapper.findAll('[data-testid^="connection-card-"]').length).toBeGreaterThan(0)
    expect(wrapper.findAll('[data-testid^="card-action-"]')).toHaveLength(0)
  })
})
