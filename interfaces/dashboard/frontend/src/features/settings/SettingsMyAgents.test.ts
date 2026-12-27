import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useUiStore } from '../../app/ui.store'
import SettingsMyAgents from './SettingsMyAgents.vue'

// T1909 RED: Settings → You → My agents (MCP) (v14 §13.3; FR-ID-033,
// FR-ID-040..043, FR-X-014, FR-X-018; P:1072-1098). The connect card with
// its per-client commands, the tool chips, and the person's tokens —
// created with a once-shown secret, revoked at once.

const server = useMswServer()

const PATS = {
  items: [
    {
      id: 'pat_cli_01',
      name: 'CI Laptop',
      project_scope: ['prj_billing_01', 'prj_search_01'],
      decision_scope: true,
      expires_at: '2099-04-01T00:00:00Z',
      created_at: '2026-01-01T00:00:00Z',
      revoked_at: null,
      last_used_at: '2026-02-15T08:30:00Z',
    },
    {
      id: 'pat_old_02',
      name: 'Scratch',
      project_scope: ['prj_billing_01'],
      decision_scope: false,
      expires_at: '2099-04-01T00:00:00Z',
      created_at: '2026-01-02T00:00:00Z',
      revoked_at: null,
      last_used_at: null,
    },
    {
      id: 'pat_dead_03',
      name: 'Revoked once',
      project_scope: ['prj_billing_01'],
      decision_scope: false,
      expires_at: '2099-04-01T00:00:00Z',
      created_at: '2026-01-03T00:00:00Z',
      revoked_at: '2026-01-04T00:00:00Z',
      last_used_at: null,
    },
  ],
  next_cursor: null,
}

beforeEach(() => {
  setActivePinia(createPinia())
})

async function seed(kind: 'person' | 'agent_session' = 'person') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: {
          id: kind === 'agent_session' ? 'ses_agent' : 'usr_ann_01',
          kind,
          display_name: 'Ann',
        },
        projects: [
          { project: { id: 'prj_billing_01', name: 'Billing' }, role: 'tech_lead' },
          { project: { id: 'prj_search_01', name: 'Search' }, role: 'viewer' },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
    http.get('*/api/v1/me/pats', () => HttpResponse.json(PATS as never)),
  )
  await useAuthStore().loadMe()
}

describe('SettingsMyAgents', () => {
  it('the connect card reads its lines, the tabs and the per-client commands', async () => {
    await seed()
    // The planned sign-in line is an Enterprise one (§16.4).
    useCapabilitiesStore().capabilities = {
      edition: 'enterprise',
      features: {},
      limits: {},
      licence: null,
    }
    const w = mount(SettingsMyAgents)
    await flushPromises()

    const card = w.get('[data-testid="mcp-card"]')
    expect(card.text()).toContain('Connect your agent')
    expect(card.text()).toContain(
      'Claude Code, Codex, Cursor or any MCP client · your subscription pays for your conversation, the factory pays for runs',
    )
    const tabs = card.findAll('[data-testid^="mcp-tab-"]')
    expect(tabs.map((t) => t.attributes('data-testid'))).toEqual([
      'mcp-tab-claude',
      'mcp-tab-codex',
      'mcp-tab-cursor',
    ])
    expect(tabs[0].attributes('aria-pressed')).toBe('true')
    expect(card.get('[data-testid="mcp-command"]').text()).toBe(
      'claude mcp add --transport http kroker https://<your-kroker-host>/mcp',
    )
    await tabs[1].trigger('click')
    expect(card.get('[data-testid="mcp-command"]').text()).toBe(
      '# ~/.codex/config.toml\n[mcp_servers.kroker]\nurl = "https://<your-kroker-host>/mcp"',
    )
    expect(tabs[1].attributes('aria-pressed')).toBe('true')
    expect(tabs[0].attributes('aria-pressed')).toBe('false')
    expect(card.get('[data-testid="mcp-note"]').text()).toBe(
      'Planned: remote sign-in through your company SSO, with every action recorded as you. Today the MCP server is local stdio with a self-asserted actor and must not be exposed. The commands above are illustrative.',
    )
  })

  it('the tool chips: twelve shipped and two planned, with the confirm paragraph', async () => {
    await seed()
    const w = mount(SettingsMyAgents)
    await flushPromises()

    const chips = w.findAll('[data-testid^="mcp-tool-"]')
    expect(chips).toHaveLength(14)
    expect(chips[0].attributes('data-testid')).toBe('mcp-tool-list_runs')
    expect(chips[0].text()).toBe('list_runs')
    const planned = chips.filter((c) => c.attributes('data-planned') === 'true')
    expect(planned.map((c) => c.text())).toEqual(['pull_task · planned', 'push_task · planned'])
    expect(w.text()).toContain(
      'Writes ask you to confirm in your client. Planned: pull_task hands you the worktree and the session of a task and pauses the run; push_task sends your commit back, where frozen tests run first, then review and QA in a clean context.',
    )
  })

  it('the token rows read name, scope, used, expiry and the decision flag', async () => {
    await seed()
    const w = mount(SettingsMyAgents)
    await flushPromises()

    const rows = w.findAll('[data-testid="pat-row"]')
    expect(rows).toHaveLength(2) // a revoked token is not listed
    expect(rows[0].text()).toContain('CI Laptop')
    expect(rows[0].get('[data-testid="pat-scope"]').text()).toBe('Billing, Search')
    expect(rows[0].get('[data-testid="pat-used"]').text()).toBe('used 2026-02-15')
    expect(rows[0].get('[data-testid="pat-expires"]').text()).toBe('expires 2099-04-01')
    expect(rows[0].get('[data-testid="pat-decision-flag"]').text()).toBe('answers decisions')
    expect(rows[1].get('[data-testid="pat-used"]').text()).toBe('never used')
    expect(rows[1].find('[data-testid="pat-decision-flag"]').exists()).toBe(false)
  })

  it('revoke deletes and toasts; a refusal falls back', async () => {
    await seed()
    const ui = useUiStore()
    const w = mount(SettingsMyAgents)
    await flushPromises()

    const deletes: string[] = []
    server.use(
      http.delete('*/api/v1/me/pats/pat_cli_01', ({ request }) => {
        deletes.push(String(request.url))
        return new HttpResponse(null, { status: 204 })
      }),
    )
    await w.get('[data-testid="pat-revoke-pat_cli_01"]').trigger('click')
    await flushPromises()
    expect(deletes).toHaveLength(1)
    expect(ui.toasts.at(-1)?.msg).toBe('CI Laptop revoked · it stops working now')
    expect(w.findAll('[data-testid="pat-row"]')).toHaveLength(1)

    server.use(http.delete('*/api/v1/me/pats/*', () => HttpResponse.error()))
    await w.get('[data-testid="pat-revoke-pat_old_02"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not revoke the token')
  })

  it('the create form: defaults, the disabled gate, and the once-shown secret', async () => {
    await seed()
    const ui = useUiStore()
    const w = mount(SettingsMyAgents)
    await flushPromises()

    const form = w.get('[data-testid="pat-create-form"]')
    expect(form.element.classList.contains('create-form')).toBe(true)
    const name = form.get('[data-testid="pat-name-input"]')
    const boxes = form.findAll('[data-testid^="pat-project-"]')
    expect(boxes.map((b) => b.attributes('data-testid'))).toEqual([
      'pat-project-prj_billing_01',
      'pat-project-prj_search_01',
    ])
    expect((boxes[0].element as HTMLInputElement).checked).toBe(true)
    expect((boxes[1].element as HTMLInputElement).checked).toBe(false)
    const expires = form.get('[data-testid="pat-expires-input"]')
    expect((expires.element as HTMLInputElement).type).toBe('date')
    expect((expires.element as HTMLInputElement).value).toMatch(/^\d{4}-\d{2}-\d{2}$/)
    expect(
      (form.get('[data-testid="pat-decision-scope"]').element as HTMLInputElement).checked,
    ).toBe(false)
    expect((form.get('[data-testid="pat-create-btn"]').element as HTMLButtonElement).disabled).toBe(
      true,
    ) // no name yet

    await name.setValue('CI Laptop')
    expect((form.get('[data-testid="pat-create-btn"]').element as HTMLButtonElement).disabled).toBe(
      false,
    )

    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.post('*/api/v1/me/pats', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(
          {
            ...PATS.items[0],
            id: 'pat_new_01',
            name: 'CI Laptop',
            secret: 'kpat_new_secret_01',
          },
          { status: 201 },
        )
      }),
    )
    await form.trigger('submit')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({
      name: 'CI Laptop',
      project_scope: ['prj_billing_01'],
      expires_at: `${(expires.element as HTMLInputElement).value}T00:00:00Z`,
      decision_scope: false,
    })
    const banner = w.get('[data-testid="pat-secret-banner"]')
    expect(banner.text()).toContain('kpat_new_secret_01')
    expect((name.element as HTMLInputElement).value).toBe('')
    expect(ui.toasts.at(-1)?.msg).toBe('Token "CI Laptop" created · the secret is shown once')
    expect(
      w
        .findAll('[data-testid="pat-row"]')
        .map((r) => r.text())
        .some((t) => t.includes('CI Laptop')),
    ).toBe(true)
    // the secret is gone after a remount
    const again = mount(SettingsMyAgents)
    await flushPromises()
    expect(again.find('[data-testid="pat-secret-banner"]').exists()).toBe(false)
    again.unmount()
  })

  it('a refused create keeps the form and toasts its fallback', async () => {
    await seed()
    const ui = useUiStore()
    const w = mount(SettingsMyAgents)
    await flushPromises()
    server.use(http.post('*/api/v1/me/pats', () => HttpResponse.error()))
    const form = w.get('[data-testid="pat-create-form"]')
    await form.get('[data-testid="pat-name-input"]').setValue('CI Laptop')
    await form.trigger('submit')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not create the token')
    expect(w.find('[data-testid="pat-create-form"]').exists()).toBe(true)
  })

  it('the empty and the failed list read on their own', async () => {
    await seed()
    server.use(
      http.get('*/api/v1/me/pats', () => HttpResponse.json({ items: [], next_cursor: null })),
    )
    const w = mount(SettingsMyAgents)
    await flushPromises()
    expect(w.get('[data-testid="pats-empty"]').text()).toBe('No tokens yet.')
    w.unmount()

    server.use(
      http.get('*/api/v1/me/pats', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const failed = mount(SettingsMyAgents)
    await flushPromises()
    expect(failed.get('[data-testid="pats-error"]').text()).toBe('Your tokens could not be loaded.')
    failed.unmount()
  })

  it('an agent principal sees no form and no revoke', async () => {
    await seed('agent_session')
    const w = mount(SettingsMyAgents)
    await flushPromises()
    expect(w.find('[data-testid="pat-create-form"]').exists()).toBe(false)
    expect(w.find('[data-testid="pat-revoke-pat_cli_01"]').exists()).toBe(false)
    // the reads still render
    expect(w.findAll('[data-testid="pat-row"]')).toHaveLength(2)
  })

  it('names company SSO only outside Community (§16.4)', async () => {
    await seed()
    const capabilities = useCapabilitiesStore()
    capabilities.capabilities = { edition: 'community', features: {}, limits: {}, licence: null }
    const w = mount(SettingsMyAgents)
    await flushPromises()
    expect(w.get('[data-testid="mcp-note"]').text()).not.toContain('SSO')
    expect(w.get('[data-testid="mcp-note"]').text()).toContain('must not be exposed')

    capabilities.capabilities = { edition: 'enterprise', features: {}, limits: {}, licence: null }
    await flushPromises()
    expect(w.get('[data-testid="mcp-note"]').text()).toContain('company SSO')
    w.unmount()
  })
})
