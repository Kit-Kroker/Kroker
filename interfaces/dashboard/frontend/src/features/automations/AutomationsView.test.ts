import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import AutomationsView from './AutomationsView.vue'

const server = useMswServer()

describe('AutomationsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders templates, Yours list, From Kroker, and supports Run now & Go live', async () => {
    const auth = useAuthStore()
    await auth.loadMe()

    const wrapper = mount(AutomationsView)
    await flushPromises()

    expect(wrapper.find('[data-testid="automation-templates"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="automation-row-aut_issue_triage"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="automations-from-kroker"]').exists()).toBe(true)

    await wrapper.get('[data-testid="runnow-aut_issue_triage"]').trigger('click')
    await flushPromises()

    await wrapper.get('[data-testid="golive-aut_issue_triage"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="automation-row-aut_issue_triage"]').text()).toContain('live')
  })

  it('suppresses mutating controls for agent principals (Rule 15)', async () => {
    server.use(
      http.get('*/me', () =>
        HttpResponse.json({
          principal: { id: 'ses_agent', kind: 'agent_session', display_name: 'Agent' },
          projects: [{ project: { id: 'prj_billing', name: 'Billing' }, role: 'developer' }],
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
    )
    const auth = useAuthStore()
    await auth.loadMe()

    const wrapper = mount(AutomationsView)
    await flushPromises()

    expect(wrapper.find('[data-testid="golive-aut_issue_triage"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="runnow-aut_issue_triage"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="toggle-aut_issue_triage"]').exists()).toBe(false)
  })
})
