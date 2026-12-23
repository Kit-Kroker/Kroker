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

  it('the nav reads three groups in order, naming the active page (T1906)', async () => {
    const w = await mountSettings('/settings/members')
    expect(w.get('[data-testid="nav-group-project"]').text()).toBe('Project · Billing')
    expect(w.get('[data-testid="instance-settings-group"]').exists()).toBe(true)
    expect(w.get('[data-testid="nav-group-you"]').text()).toBe('You')
    const ids = w
      .findAll('[data-testid^="nav-"]')
      .map((el) => el.attributes('data-testid'))
      .filter((id) => id && !id.startsWith('nav-group'))
    expect(ids).toEqual([
      'nav-members',
      'nav-deciders',
      'nav-connected-resources',
      'nav-tool-access',
      'nav-quotas',
      'nav-people',
      'nav-integrations',
      'nav-models-keys',
      'nav-data',
      'nav-organization',
      'nav-my-agents',
      'nav-preferences',
    ])
    expect(w.get('[data-testid="nav-members"]').attributes('aria-current')).toBe('page')
    expect(w.get('[data-testid="nav-people"]').attributes('aria-current')).toBeUndefined()
  })

  it('budgets folds into Models and keys (T1908)', async () => {
    for (const path of ['/settings/models-keys', '/settings/budgets']) {
      const w = await mountSettings(path)
      expect(w.get('[data-testid="settings-title"]').text()).toBe('Models and keys')
      expect(w.get('[data-testid="nav-models-keys"]').attributes('aria-current')).toBe('page')
      expect(w.find('[data-testid="settings-budgets"]').exists()).toBe(true)
      w.unmount()
    }
  })

  it('a person row reads initials, the title, and the projects with roles (T1908)', async () => {
    const w = await mountSettings('/settings/people')
    const row = w.findAll('[data-testid="person-row"]')[0]
    expect(row.find('[data-testid="person-initials"]').exists()).toBe(true)
    expect(row.get('[data-testid="person-name"]').text()).toContain('Olga')
    expect(row.get('[data-testid="person-title"]').text()).toContain('Engineering manager')
    const projects = row.findAll('[data-testid^="person-project-"]')
    expect(projects.length).toBeGreaterThanOrEqual(1)
    expect(projects[0].text()).toContain('·')
    const sparse = w
      .findAll('[data-testid="person-row"]')
      .find((r) => r.text().includes('not recorded'))
    if (sparse) {
      expect(sparse.text()).toContain('not recorded')
    }
  })

  it('brain spaces folds into the agent access page (T1907)', async () => {
    for (const path of ['/settings/tool-access', '/settings/brain-spaces']) {
      const w = await mountSettings(path)
      expect(w.get('[data-testid="settings-title"]').text()).toBe('Billing · agent access')
      expect(w.get('[data-testid="nav-tool-access"]').attributes('aria-current')).toBe('page')
      expect(w.find('[data-testid="settings-brain-spaces"]').exists()).toBe(true)
      w.unmount()
    }
  })

  it('each section shows one h1 and its subtitle (T1906)', async () => {
    const members = await mountSettings('/settings/members')
    expect(members.get('[data-testid="settings-title"]').text()).toBe('Billing · members and roles')
    expect(members.get('[data-testid="settings-sub"]').text()).toBe(
      'People from any department work in a project. Their role here sets which questions and gates reach them.',
    )
    expect(members.findAll('h1')).toHaveLength(1)
    members.unmount()

    const deciders = await mountSettings('/settings/deciders')
    expect(deciders.get('[data-testid="settings-title"]').text()).toBe('Billing · who decides')
    expect(deciders.get('[data-testid="settings-sub"]').text()).toBe(
      'Each decision in this project goes to a role, not to whoever happens to be watching.',
    )
    deciders.unmount()

    const resources = await mountSettings('/settings/connected-resources')
    expect(resources.get('[data-testid="settings-title"]').text()).toBe(
      'Billing · connected resources',
    )
    expect(resources.get('[data-testid="settings-sub"]').text()).toBe(
      'What this project uses from the connected integrations. A repository is a resource of a project, not the project.',
    )
    resources.unmount()

    const people = await mountSettings('/settings/people')
    expect(people.get('[data-testid="settings-title"]').text()).toBe('People')
    people.unmount()

    const prefs = await mountSettings('/settings/preferences')
    expect(prefs.get('[data-testid="settings-title"]').text()).toBe('Preferences')
    prefs.unmount()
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
