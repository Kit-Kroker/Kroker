import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import ConnectModal from './ConnectModal.vue'
import SettingsIntegrations from './SettingsIntegrations.vue'

// T1908 RED: Settings → Integrations (v14 §13.2; FR-CON-001..003,
// FR-CON-010..013, FR-X-018; P:966-1030, 2598-2623). Eight group cards of
// connections and catalogue cards; a manager acts per card — Manage, Fix,
// Connect — and the Connect modal walks review then consent.

const server = useMswServer()

function seed(role: 'owner' | 'developer' = 'owner') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          {
            project: { id: 'prj_billing', name: 'Billing' },
            description: 'Billing',
            role: role === 'owner' ? 'owner' : 'developer',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
    http.get('*/api/v1/capabilities', () =>
      HttpResponse.json({
        edition: 'company',
        features: {},
        limits: { seats: null, projects: null },
        licence: null,
      }),
    ),
  )
}

const CONNECTIONS = {
  items: [
    {
      id: 'con_github',
      kind: 'github',
      scopes: ['repo', 'workflow'],
      egress_host: 'github.com',
      secret_ref: 'ref/github',
      status: 'connected',
      detail: 'The token is current.',
      connected_by: 'usr_tess',
      projects: [
        { id: 'prj_billing', name: 'Billing' },
        { id: 'prj_ops', name: 'Ops' },
      ],
      etag: '"con-gh-1"',
    },
    {
      id: 'con_slack',
      kind: 'slack',
      scopes: ['chat:write'],
      egress_host: 'slack.com',
      secret_ref: 'ref/slack',
      status: 'needs_attention',
      detail: 'The token expired.',
      connected_by: 'usr_tess',
      projects: [],
      etag: '"con-sl-1"',
    },
  ],
  page: { next_cursor: null },
}

const PEOPLE = {
  items: [
    { id: 'usr_tess', email: 'tess@kroker.io', display_name: 'Tess', title: null, projects: [] },
  ],
  next_cursor: null,
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockIntegrations(over: { connections?: unknown; people?: unknown } = {}) {
  let reads = 0
  server.use(
    http.get('*/api/v1/connections', () => {
      reads += 1
      return over.connections === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.connections ?? CONNECTIONS) as never)
    }),
    http.get('*/api/v1/people', () => HttpResponse.json((over.people ?? PEOPLE) as never)),
  )
  return { readsOf: () => reads }
}

describe('SettingsIntegrations', () => {
  it('the note, the group cards with their labels and descriptions', async () => {
    seed('owner')
    mockIntegrations()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()

    expect(w.get('[data-testid="integrations-note"]').text()).toBe(
      'Owners connect · project leads bind what is connected to their project · every change is a policy diff in the audit log.',
    )
    const code = w.get('[data-testid="integrations-group-code"]')
    expect(code.text()).toContain('Code and delivery')
    expect(code.text()).toContain('Where the factory builds and ships')
    expect(w.get('[data-testid="integrations-group-work"]').text()).toContain(
      'Where work comes from and where status goes back',
    )
  })

  it('a connection card reads name, status with tone, the detail and the meta', async () => {
    seed('owner')
    mockIntegrations()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()

    const gh = w.get('[data-testid="connection-card-con_github"]')
    expect(gh.text()).toContain('GitHub')
    const status = gh.get('[data-testid="card-status"]')
    expect(status.text()).toBe('Connected')
    expect(status.attributes('data-tone')).toBe('done')
    expect(gh.text()).toContain('The token is current.')
    expect(gh.text()).toContain('by Tess · 2 projects')
    const action = gh.get('[data-testid="card-action-con_github"]')
    expect(action.text()).toBe('Manage')

    const slack = w.get('[data-testid="connection-card-con_slack"]')
    expect(slack.get('[data-testid="card-status"]').text()).toBe('Needs attention')
    expect(slack.get('[data-testid="card-status"]').attributes('data-tone')).toBe('waiting')
    expect(slack.get('[data-testid="card-action-con_slack"]').text()).toBe('Fix')
  })

  it('a complete read adds catalogue cards; an incomplete one does not', async () => {
    seed('owner')
    mockIntegrations()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()
    // complete: next_cursor null — every unbound catalogue kind gets a card
    const linear = w.get('[data-testid="integration-linear"]')
    expect(linear.text()).toContain('Linear')
    expect(linear.get('[data-testid="card-status"]').text()).toBe('Not connected')
    expect(linear.get('[data-testid="card-action-linear"]').text()).toBe('Connect')
    expect(w.find('[data-testid="connection-meta-integration-linear"]').exists()).toBe(false)
    w.unmount()

    mockIntegrations({ connections: { ...CONNECTIONS, page: { next_cursor: 'c2' } } })
    const partial = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()
    expect(partial.find('[data-testid="integration-linear"]').exists()).toBe(false)
    partial.unmount()
  })

  it('a non-manager reads without actions; a failed read errors', async () => {
    seed('developer')
    mockIntegrations()
    const w = mount(SettingsIntegrations, { props: { canManage: false } })
    await flushPromises()
    expect(w.find('[data-testid="card-action-con_github"]').exists()).toBe(false)
    w.unmount()

    seed('owner')
    mockIntegrations({ connections: 'fail' })
    const failed = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()
    expect(failed.get('[data-testid="integrations-error"]').text()).toBe(
      'The integrations could not be loaded.',
    )
  })

  it('the connect modal reviews, requests the connection and re-reads', async () => {
    seed('owner')
    const { readsOf } = mockIntegrations()
    const ui = useUiStore()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()
    const readsOnLoad = readsOf()

    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.post('*/api/v1/connections', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(
          {
            id: 'con_linear',
            kind: 'linear',
            scopes: ['issues:read'],
            egress_host: 'api.linear.io',
            audit_entry: true,
            status: 'not_connected',
          },
          { status: 201 },
        )
      }),
    )
    await w.get('[data-testid="card-action-linear"]').trigger('click')
    const modal = w.get('[data-testid="connect-modal"]')
    expect(modal.text()).toContain('Connect Linear')
    expect(modal.text()).toContain('Work and tickets')
    expect(modal.text()).toContain(
      'You authorize in Linear; Kroker stores the credential in the vault and hands agents only short-lived, per-run tokens.',
    )
    await modal.get('[data-testid="connect-scopes"]').setValue('issues:read')
    await modal.get('[data-testid="connect-review"]').trigger('click')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({ kind: 'linear', scopes: ['issues:read'] })
    // the review: the diff lines by group
    expect(modal.text()).toContain('+ egress allow: api.linear.io')
    expect(modal.text()).toContain(
      '+ credential in the vault (E-59) · agents get per-run tokens only',
    )
    expect(modal.text()).toContain('+ triage source: Linear items open chats in the owning project')
    expect(modal.text()).toContain('issues:read')
    expect(modal.get('[data-testid="connect-pending"]').text()).toBe(
      'The connection takes effect when consent completes in Linear. Until then it reads Not connected.',
    )
    expect(modal.text()).toContain('Owners only · recorded in the audit log')

    await modal.get('[data-testid="connect-close"]').trigger('click')
    await flushPromises()
    expect(readsOf()).toBeGreaterThan(readsOnLoad) // the list re-read
    expect(ui.toasts.at(-1)?.msg).not.toBe('Could not request the connection')
  })

  it('a refused connect request toasts the problem and keeps the modal', async () => {
    seed('owner')
    mockIntegrations()
    const ui = useUiStore()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()
    server.use(
      http.post('*/api/v1/connections', () =>
        HttpResponse.json({ detail: 'That kind is not enabled.' }, { status: 422 }),
      ),
    )
    await w.get('[data-testid="card-action-linear"]').trigger('click')
    await w.get('[data-testid="connect-review"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('That kind is not enabled.')
    expect(w.find('[data-testid="connect-modal"]').exists()).toBe(true)
  })

  it('the manage mode saves scopes under If-Match and disconnects on the second click', async () => {
    seed('owner')
    mockIntegrations()
    const ui = useUiStore()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()

    const patches: Array<{ ifMatch: string | null; body: unknown }> = []
    const deletes: string[] = []
    server.use(
      http.patch('*/api/v1/connections/con_github', async ({ request }) => {
        patches.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return HttpResponse.json({ ...CONNECTIONS.items[0], scopes: ['repo'], etag: '"con-gh-2"' })
      }),
      http.delete('*/api/v1/connections/con_github', ({ request }) => {
        deletes.push(String(request.url))
        return new HttpResponse(null, { status: 204 })
      }),
    )
    await w.get('[data-testid="card-action-con_github"]').trigger('click')
    const modal = w.get('[data-testid="connect-modal"]')
    expect(modal.text()).toContain('GitHub')
    expect(modal.text()).toContain('The token is current.')
    expect(modal.text()).toContain('github.com')
    expect(modal.text()).toContain('Billing, Ops')
    await modal.get('[data-testid="manage-scopes"]').setValue('repo')
    await modal.get('[data-testid="manage-save"]').trigger('click')
    await flushPromises()
    expect(patches).toHaveLength(1)
    expect(patches[0].ifMatch).toBe('"con-gh-1"')
    expect(patches[0].body).toEqual({ scopes: ['repo'] })
    expect(ui.toasts.at(-1)?.msg).toBe('Connection updated')

    await modal.get('[data-testid="manage-disconnect"]').trigger('click')
    expect(deletes).toHaveLength(0) // the first click only confirms
    expect(modal.get('[data-testid="manage-disconnect"]').text()).toBe('Confirm disconnect')
    await modal.get('[data-testid="manage-disconnect"]').trigger('click')
    await flushPromises()
    expect(deletes).toHaveLength(1)
    expect(ui.toasts.at(-1)?.msg).toBe('Integration disconnected')
  })

  it('a manage refusal toasts its fallback', async () => {
    seed('owner')
    mockIntegrations()
    const ui = useUiStore()
    const w = mount(SettingsIntegrations, { props: { canManage: true } })
    await flushPromises()
    server.use(http.patch('*/api/v1/connections/con_github', () => HttpResponse.error()))
    await w.get('[data-testid="card-action-con_github"]').trigger('click')
    await w.get('[data-testid="manage-save"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not update the connection')
  })
})
