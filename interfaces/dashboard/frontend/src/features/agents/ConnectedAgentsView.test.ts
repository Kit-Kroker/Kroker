import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import ConnectedAgentsView from './ConnectedAgentsView.vue'

const server = useMswServer()

function seedAuth(
  kind: 'person' | 'agent_session' = 'person',
  role: 'developer' | 'viewer' = 'developer',
) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'person'
        ? { id: 'usr_dana', kind: 'person', display_name: 'Dana' }
        : { id: 'ses_agent_1', kind: 'agent_session', display_name: 'agent-1' },
    projects: [
      {
        project: { id: 'prj_billing', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role,
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

describe('ConnectedAgentsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('lists agent sessions with quota bars and allows creating & revoking a session', async () => {
    seedAuth('person', 'developer')
    server.use(
      http.get('*/data/v1/quotas/usage', () =>
        HttpResponse.json({
          project: 'prj_billing',
          items: [
            {
              scope: 'session',
              scope_id: 'ses_dana-claude',
              counter: 'claims_open',
              window: '2026-12-11T00:00:00Z',
              used: 3,
              limit: 3,
            },
          ],
        }),
      ),
    )

    const wrapper = mount(ConnectedAgentsView)
    await flushPromises()

    const existing = wrapper.get('[data-testid="agent-session-ses_dana-claude"]')
    expect(existing.text()).toContain('Claude Code')
    expect(existing.text()).toContain('role builder · locked')
    expect(existing.text()).toContain('claims_open')
    expect(existing.text()).toContain('3 / 3')

    expect(wrapper.get('[data-testid="never-available-line"]').text()).toBe(
      'Never available to agents: score · approve · verify · registry write · hidden set · lab rules write',
    )

    await wrapper.get('.connect-form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[data-testid="created-command-banner"]').exists()).toBe(true)

    await wrapper.get('[data-testid="revoke-session-ses_dana-claude"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="agent-session-ses_dana-claude"]').classes()).toContain(
      'is-revoked',
    )
  })

  it('suppresses Connect and Revoke controls for agent principals (rule 15)', async () => {
    seedAuth('agent_session', 'developer')
    const wrapper = mount(ConnectedAgentsView)
    await flushPromises()

    expect(wrapper.find('[data-testid="connect-agent-panel"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid^="revoke-session-"]').exists()).toBe(false)
  })
})
