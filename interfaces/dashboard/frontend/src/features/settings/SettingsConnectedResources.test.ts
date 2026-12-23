import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsConnectedResources from './SettingsConnectedResources.vue'

// T1906 RED: Settings → Connected resources (v14 §13.1; FR-CON-004,
// FR-X-018). Eight group cards, one row per binding with the connection's
// status, unbind by list index, and a manager's bind form per group.

const server = useMswServer()

async function seed(
  role: 'owner' | 'developer' = 'owner',
  kind: 'person' | 'agent_session' = 'person',
) {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: {
          id: kind === 'agent_session' ? 'ses_agent' : 'usr_dana',
          kind,
          display_name: 'Dana',
        },
        projects: [
          { project: { id: 'prj_billing', name: 'Billing' }, description: 'Billing', role },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  await useAuthStore().loadMe()
}

const BINDINGS = {
  items: [
    { connection: 'con_github', kind: 'github', resource: 'kroker/api' },
    { connection: 'con_slack', kind: 'slack', resource: '#kroker-alerts' },
    { connection: 'con_sentry', kind: 'sentry', resource: 'kroker' },
  ],
  etag: '"bind-1"',
}

const CONNECTIONS = {
  items: [
    {
      id: 'con_github',
      kind: 'github',
      scopes: ['repo'],
      egress_host: 'github.com',
      secret_ref: 'ref/github',
      status: 'connected',
      etag: '"con-1"',
      detail: 'Connected',
      connected_by: 'usr_dana',
      projects: [{ id: 'prj_billing', name: 'Billing' }],
    },
    {
      id: 'con_slack',
      kind: 'slack',
      scopes: ['chat:write'],
      egress_host: 'slack.com',
      secret_ref: 'ref/slack',
      status: 'needs_attention',
      etag: '"con-2"',
      detail: 'The token expired.',
      connected_by: 'usr_dana',
      projects: [],
    },
    {
      id: 'con_sentry',
      kind: 'sentry',
      scopes: ['project:read'],
      egress_host: 'sentry.io',
      secret_ref: 'ref/sentry',
      status: 'connected',
      etag: '"con-4"',
      detail: 'Connected',
      connected_by: 'usr_dana',
      projects: [],
    },
    {
      id: 'con_vercel',
      kind: 'vercel',
      scopes: ['deploy'],
      egress_host: 'vercel.com',
      secret_ref: 'ref/vercel',
      status: 'not_connected',
      etag: '"con-3"',
      detail: 'Not connected.',
      connected_by: null,
      projects: [],
    },
  ],
  page: { next_cursor: null },
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockResources(over: { bindings?: unknown; connections?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/projects/prj_billing/bindings', () =>
      over.bindings === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.bindings ?? BINDINGS) as never),
    ),
    http.get('*/api/v1/connections', () =>
      over.connections === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.connections ?? CONNECTIONS) as never),
    ),
  )
}

describe('SettingsConnectedResources', () => {
  it('eight group cards in order; rows grouped by kind with their status', async () => {
    await seed('owner')
    mockResources()
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const groups = w.findAll('[data-testid^="resources-group-"]')
    expect(groups.map((g) => g.attributes('data-testid'))).toEqual([
      'resources-group-code',
      'resources-group-work',
      'resources-group-comms',
      'resources-group-observe',
      'resources-group-product',
      'resources-group-support',
      'resources-group-knowledge',
      'resources-group-engine',
    ])
    expect(groups[0].text()).toContain('Code and delivery')
    const githubRow = groups[0].get('[data-testid="resource-row-con_github"]')
    expect(githubRow.text()).toContain('GitHub')
    expect(githubRow.text()).toContain('kroker/api')
    const dot = githubRow.get('[data-testid="resource-status-con_github"]')
    expect(dot.attributes('data-status')).toBe('connected')
    expect(dot.text()).toContain('connected')
    const slackDot = groups[2].get('[data-testid="resource-status-con_slack"]')
    expect(slackDot.attributes('data-status')).toBe('needs_attention')
    expect(groups[4].get('[data-testid="group-empty"]').text()).toBe('Nothing bound')
  })

  it('a failed connections read marks every row unknown; a failed bindings read errors', async () => {
    await seed('owner')
    mockResources({ connections: 'fail' })
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    const dot = w.get('[data-testid="resource-status-con_github"]')
    expect(dot.attributes('data-status')).toBe('unknown')
    expect(w.find('[data-testid="resources-error"]').exists()).toBe(false)

    server.use(
      http.get('*/api/v1/projects/prj_billing/bindings', () =>
        HttpResponse.json({ detail: 'down' }, { status: 500 }),
      ),
    )
    const broken = mount(SettingsConnectedResources, {
      props: { projectId: 'prj_billing' },
    })
    await flushPromises()
    expect(broken.get('[data-testid="resources-error"]').text()).toBe(
      'The connected resources could not be loaded.',
    )
    broken.unmount()
  })

  it('a manager binds: the form offers the group’s live connections and keeps the rest', async () => {
    await seed('owner')
    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    mockResources()
    server.use(
      http.put('*/api/v1/projects/prj_billing/bindings', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return HttpResponse.json({ ...BINDINGS, etag: '"bind-2"' })
      }),
    )
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const code = w.get('[data-testid="resources-group-code"]')
    expect(code.get('[data-testid="bind-open-code"]').text()).toBe('Change')
    await code.get('[data-testid="bind-open-code"]').trigger('click')
    const codeOptions = code.findAll('option').map((o) => o.attributes('value'))
    expect(codeOptions).toEqual(['con_github']) // vercel is not_connected
    const observe = w.get('[data-testid="resources-group-observe"]')
    expect(observe.get('[data-testid="bind-open-observe"]').text()).toBe('Change')
    expect(w.get('[data-testid="bind-open-product"]').text()).toBe('Bind')
    await observe.get('[data-testid="bind-open-observe"]').trigger('click')
    const form = observe.get('[data-testid="bind-form-observe"]')
    const options = Array.from(
      (form.get('[data-testid="bind-connection"]').element as HTMLSelectElement).options,
    ).map((o) => o.value)
    expect(options).toEqual(['con_sentry']) // only this group's, and only not not_connected
    await form.get('[data-testid="bind-connection"]').setValue('con_sentry')
    await form.get('[data-testid="bind-resource-input"]').setValue('kroker/frontend')
    await form.trigger('submit')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"bind-1"')
    expect(puts[0].body).toEqual({
      items: [
        { connection: 'con_github', kind: 'github', resource: 'kroker/api' },
        { connection: 'con_slack', kind: 'slack', resource: '#kroker-alerts' },
        { connection: 'con_sentry', kind: 'sentry', resource: 'kroker' },
        { connection: 'con_sentry', kind: 'sentry', resource: 'kroker/frontend' },
      ],
    })
  })

  it('a 412 toasts and re-reads; another refusal toasts the detail; no connection shows its line', async () => {
    await seed('owner')
    mockResources()
    const ui = useUiStore()
    let reads = 0
    server.use(
      http.get('*/api/v1/projects/prj_billing/bindings', () => {
        reads += 1
        return HttpResponse.json(BINDINGS as never)
      }),
      http.put('*/api/v1/projects/prj_billing/bindings', () =>
        HttpResponse.json({ detail: 'stale' }, { status: 412 }),
      ),
    )
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    const readsOnLoad = reads
    await w.get('[data-testid="bind-open-observe"]').trigger('click')
    await w.get('[data-testid="bind-connection"]').setValue('con_sentry')
    await w.get('[data-testid="bind-resource-input"]').setValue('kroker/x')
    await w.get('[data-testid="bind-form-observe"]').trigger('submit')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Changed elsewhere. Reloaded.')
    expect(reads).toBeGreaterThan(readsOnLoad)

    server.use(
      http.put('*/api/v1/projects/prj_billing/bindings', () =>
        HttpResponse.json({ detail: 'The resource is not reachable.' }, { status: 422 }),
      ),
    )
    await w.get('[data-testid="bind-form-observe"]').trigger('submit')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('The resource is not reachable.')

    // a group whose only connection is not connected shows its line
    const work = w.get('[data-testid="resources-group-work"]')
    await work.get('[data-testid="bind-open-work"]').trigger('click')
    expect(work.get('[data-testid="bind-none-work"]').text()).toBe(
      'Nothing is connected for this group yet. An owner connects it under Integrations.',
    )
  })

  it('unbind sits on each row for a manager, by its index in the whole list', async () => {
    await seed('owner')
    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    mockResources()
    server.use(
      http.put('*/api/v1/projects/prj_billing/bindings', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return HttpResponse.json({ items: BINDINGS.items.slice(1), etag: '"bind-2"' })
      }),
    )
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    await w.get('[data-testid="unbind-0"]').trigger('click')
    await flushPromises()
    expect(puts[0].ifMatch).toBe('"bind-1"')
    expect(puts[0].body).toEqual({
      items: [
        { connection: 'con_slack', kind: 'slack', resource: '#kroker-alerts' },
        { connection: 'con_sentry', kind: 'sentry', resource: 'kroker' },
      ],
    })
  })

  it('a non-manager and an agent read without the controls', async () => {
    await seed('developer')
    mockResources()
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.find('[data-testid="bind-open-code"]').exists()).toBe(false)
    expect(w.find('[data-testid="unbind-0"]').exists()).toBe(false)
    w.unmount()

    await seed('owner', 'agent_session')
    mockResources()
    const agent = mount(SettingsConnectedResources, {
      props: { projectId: 'prj_billing' },
    })
    await flushPromises()
    expect(agent.find('[data-testid="bind-open-code"]').exists()).toBe(false)
    expect(agent.find('[data-testid="unbind-0"]').exists()).toBe(false)
  })

  it('a late answer for a previous project never replaces the current one', async () => {
    await seed('owner')
    mockResources()
    server.use(
      http.get('*/api/v1/projects/prj_billing/bindings', async () => {
        await new Promise((r) => setTimeout(r, 60))
        return HttpResponse.json(BINDINGS as never)
      }),
      http.get('*/api/v1/projects/prj_ops/bindings', () =>
        HttpResponse.json({
          items: [{ connection: 'con_vercel', kind: 'vercel', resource: 'ops-site' }],
          etag: '"bind-ops"',
        }),
      ),
    )
    const w = mount(SettingsConnectedResources, { props: { projectId: 'prj_billing' } })
    await w.setProps({ projectId: 'prj_ops' })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    const text = w.get('[data-testid="resources-group-code"]').text()
    expect(text).toContain('ops-site')
    expect(text).not.toContain('kroker/api')
  })
})
