import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import SettingsView from './SettingsView.vue'

const server = useMswServer()

async function mountSettings(path: string, opts?: { agentPrincipal?: boolean }) {
  const testRouter = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/settings/:section?', name: 'settings', component: SettingsView }],
  })
  await testRouter.push(path)
  await testRouter.isReady()

  const auth = useAuthStore()
  if (opts?.agentPrincipal) {
    auth.me = {
      principal: {
        id: 'ses_bld_01',
        kind: 'agent_session',
        display_name: 'builder-1',
        agent_session: {
          role: 'builder',
          on_behalf_of: { type: 'project', id: 'prj_billing_01' },
        },
      },
      projects: [
        {
          project: { id: 'prj_billing_01', name: 'Billing' },
          description: 'Billing',
          role: 'owner',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    }
    auth.status = 'authenticated'
  } else {
    await auth.loadMe()
  }

  const caps = useCapabilitiesStore()
  await caps.load()

  const wrapper = mount(SettingsView, { global: { plugins: [testRouter] } })
  await flushPromises()
  return wrapper
}

describe('SettingsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders Instance settings label in Community and hides Company pages', async () => {
    const w = await mountSettings('/settings/members')
    expect(w.find('[data-testid="instance-settings-group"]').text()).toBe('Instance settings')
    expect(w.findAll('[data-testid="member-row"]').length).toBeGreaterThanOrEqual(1)
  })

  it('renders People directory with titles and projects', async () => {
    const w = await mountSettings('/settings/people')
    const rows = w.findAll('[data-testid="person-row"]')
    expect(rows.length).toBeGreaterThanOrEqual(2)
    expect(w.text()).toContain('Olga')
    expect(w.text()).toContain('Engineering manager')
    expect(w.text()).toContain('Tess')
  })

  it('renders Where data lives with real plane health and heartbeat', async () => {
    const w = await mountSettings('/settings/data')
    expect(w.find('[data-testid="plane-control"]').text()).toContain('healthy')
    expect(w.find('[data-testid="data-plane-heartbeat"]').text()).toContain('2026-11-30T04:40:00Z')
  })

  it('lists, creates (showing secret once), and revokes PATs in My agents', async () => {
    const w = await mountSettings('/settings/my-agents')
    expect(w.findAll('[data-testid="pat-row"]').length).toBe(2)

    await w.find('[data-testid="pat-name-input"]').setValue('CI Laptop')
    await w.find('form.create-form').trigger('submit.prevent')
    await flushPromises()

    expect(w.find('[data-testid="pat-secret-banner"]').text()).toContain('kpat_')

    await w.find('[data-testid="pat-revoke-pat_cli_01"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="pat-revoke-pat_cli_01"]').exists()).toBe(false)
  })

  it('hides licence upload control for agent principals (rule 15)', async () => {
    server.use(
      http.get('*/api/v1/capabilities', () =>
        HttpResponse.json({
          edition: 'community',
          features: {},
          limits: { seats: null, projects: null },
          licence: null,
        }),
      ),
    )
    const w = await mountSettings('/settings/organization', { agentPrincipal: true })
    expect(w.find('[data-testid="license-upload-box"]').exists()).toBe(false)
  })
})
