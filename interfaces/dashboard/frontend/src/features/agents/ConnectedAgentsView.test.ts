import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import ConnectedAgentsView from './ConnectedAgentsView.vue'

// T2005 RED: Factory -> Connected agents (v14 §8.5; FR-GW-002, FR-GW-008,
// FR-GW-015..017, FR-X-018; P:1113-1153). The explainer and the connect
// toggle, the session rows over sessionView, usage read per distinct
// project, revoke, and the ConnectPanel through the view.

const server = useMswServer()

type AgentConnection = components['schemas']['AgentConnection']
type QuotaUsageItem = DataPlane['schemas']['QuotaUsageItem']
type Seed = { id: string; name: string; role: 'developer' | 'tech_lead' | 'viewer' }

const todayAt = (h: number, m: number) => {
  const d = new Date()
  d.setHours(h, m, 0, 0)
  return d.toISOString()
}

const yesterdayAt = (h: number, m: number) => {
  const d = new Date()
  d.setDate(d.getDate() - 1)
  d.setHours(h, m, 0, 0)
  return d.toISOString()
}

const session = (over: Partial<AgentConnection> & { id: string }): AgentConnection =>
  ({
    client: 'claude_code',
    internal: true,
    on_behalf_of: 'usr_ann_01',
    project: { id: 'prj_billing', name: 'Billing' },
    created_at: todayAt(9, 30),
    role: 'builder',
    model_family: 'claude',
    family_verified: true,
    tools: ['board.read', 'brain.read'],
    state: 'live',
    ...over,
  }) as AgentConnection

const LIVE = session({ id: 'ses_live_01' })
const WAITING = session({
  id: 'ses_wait_01',
  client: 'codex_cli',
  internal: false,
  on_behalf_of: 'prj_atlas',
  project: { id: 'prj_atlas', name: 'Atlas' },
  role: 'researcher',
  model_family: 'gpt',
  family_verified: false,
  state: 'waiting_for_first_call',
  created_at: yesterdayAt(14, 5),
})
const OFF = session({
  id: 'ses_off_01',
  client: 'cursor',
  role: 'auditor',
  model_family: 'cursor',
  family_verified: false,
  state: 'revoked',
  revoked_at: yesterdayAt(18, 0),
  created_at: '2026-12-01T08:00:00Z',
})
const NEW = session({
  id: 'ses_new_01',
  state: 'waiting_for_first_call',
  created_at: todayAt(18, 1),
})

const listOk = (items: AgentConnection[]) =>
  HttpResponse.json({ items, page: { next_cursor: null } })

const peopleOk = () =>
  HttpResponse.json({
    items: [
      {
        id: 'usr_ann_01',
        email: 'ann@kroker.io',
        display_name: 'Ann',
        title: 'Engineering manager',
        projects: [],
      },
    ],
    next_cursor: null,
  })

const usage = (over: Partial<QuotaUsageItem>): QuotaUsageItem =>
  ({
    scope: 'session',
    scope_id: 'ses_live_01',
    counter: 'claims_open',
    window: '2026-12-24T00:00:00Z',
    used: 2,
    ...over,
  }) as QuotaUsageItem

function usageByProject(map: Record<string, QuotaUsageItem[]>, hits?: string[]) {
  return http.get('*/data/v1/quotas/usage', ({ request }) => {
    const project = new URL(request.url).searchParams.get('project') ?? ''
    hits?.push(project)
    return HttpResponse.json({ project, items: map[project] ?? [] })
  })
}

function seedAuth(projects: Seed[], selected: string | null = null) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
    projects: projects.map((p) => ({
      project: { id: p.id, name: p.name },
      description: p.name,
      role: p.role,
    })),
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  auth.selectedProjectId = selected
  return auth
}

describe('ConnectedAgentsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    server.use(
      http.post('*/api/v1/gateway-tokens', () =>
        HttpResponse.json({ access_token: 'gwt_test', expires_in: 300 }),
      ),
    )
  })

  it('the explainer sits above the list; Connect your agent opens and closes the panel', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([])),
      usageByProject({}),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    expect(w.get('[data-testid="connected-agents-view"]').text()).toContain(
      'Agent sessions are principals, like people. Each acts on behalf of a project or a named person, with one role locked for the whole session, its own quotas and only the tools that role grants. Every claim and every edit names the session that made it.',
    )
    expect(w.find('[data-testid="connect-agent-panel"]').exists()).toBe(false)
    const toggle = w.get('[data-testid="connect-toggle"]')
    expect(toggle.text()).toBe('Connect your agent')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    await toggle.trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="connect-agent-panel"]').exists()).toBe(true)
    expect(toggle.attributes('aria-expanded')).toBe('true')
    await toggle.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="connect-agent-panel"]').exists()).toBe(false)
  })

  it('a viewer or an agent principal gets neither toggle nor panel nor revoke', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'viewer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE])),
      usageByProject({ prj_billing: [usage({})] }),
    )
    const viewer = mount(ConnectedAgentsView)
    await flushPromises()
    expect(viewer.find('[data-testid="connect-toggle"]').exists()).toBe(false)
    expect(viewer.find('[data-testid="connect-agent-panel"]').exists()).toBe(false)
    expect(viewer.find('[data-testid^="revoke-session-"]').exists()).toBe(false)

    const auth = seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    auth.me = {
      ...auth.me!,
      principal: { id: 'ses_agent_1', kind: 'agent_session', display_name: 'agent-1' },
    }
    const agent = mount(ConnectedAgentsView)
    await flushPromises()
    expect(agent.find('[data-testid="connect-toggle"]').exists()).toBe(false)
    expect(agent.find('[data-testid^="revoke-session-"]').exists()).toBe(false)
  })

  it('a row reads id, client · zone, behalf, where, role, family, tools and state', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE, WAITING, OFF])),
      http.get('*/api/v1/people', () => peopleOk()),
      usageByProject({ prj_billing: [usage({})] }),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    const live = w.get('[data-testid="agent-session-ses_live_01"]')
    expect(live.get('[data-testid="session-id"]').text()).toBe('ses_live_01')
    expect(live.get('[data-testid="session-client"]').text()).toBe('Claude Code · Internal')
    expect(live.get('[data-testid="session-behalf"]').text()).toBe('on behalf of Ann')
    expect(live.get('[data-testid="session-where"]').text()).toBe('Billing · since today 09:30')
    expect(live.get('[data-testid="session-role"]').text()).toBe('role builder 🔒')
    expect(live.get('[data-testid="session-family"]').text()).toBe('family claude')
    expect(live.get('[data-testid="session-tools"]').text()).toBe('board.read · brain.read')
    expect(live.get('[data-testid="session-state"]').text()).toBe('● live')
    expect(live.classes()).not.toContain('is-off')
    expect(live.find('[data-testid="revoke-session-ses_live_01"]').exists()).toBe(true)

    const waiting = w.get('[data-testid="agent-session-ses_wait_01"]')
    expect(waiting.get('[data-testid="session-client"]').text()).toBe('Codex CLI · External')
    expect(waiting.get('[data-testid="session-behalf"]').text()).toBe('on behalf of Atlas')
    expect(waiting.get('[data-testid="session-where"]').text()).toBe(
      'Atlas · since yesterday 14:05',
    )
    expect(waiting.get('[data-testid="session-family"]').text()).toBe('family gpt (declared)')
    expect(waiting.get('[data-testid="session-state"]').text()).toBe('● waiting for the first call')
    expect(waiting.find('[data-testid="revoke-session-ses_wait_01"]').exists()).toBe(true)

    const off = w.get('[data-testid="agent-session-ses_off_01"]')
    expect(off.classes()).toContain('is-off')
    expect(off.get('[data-testid="session-state"]').text()).toBe('● revoked')
    expect(off.find('[data-testid^="revoke-session-"]').exists()).toBe(false)
  })

  it('session-quotas reads each counter row; no rows reads no usage recorded', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE, WAITING])),
      usageByProject({
        prj_billing: [usage({ limit: 5 }), usage({ counter: 'tokens', used: 9 })],
      }),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    const live = w.get('[data-testid="agent-session-ses_live_01"]')
    expect(live.get('[data-testid="quota-claims_open"]').text()).toContain('claims')
    expect(live.get('[data-testid="quota-claims_open"]').text()).toContain('2 / 5')
    expect(live.get('[data-testid="quota-tokens"]').text()).toContain('tokens')
    expect(live.get('[data-testid="quota-tokens"]').text()).toContain('9 · no cap')
    expect(
      w
        .get('[data-testid="agent-session-ses_wait_01"]')
        .get('[data-testid="session-quotas"]')
        .text(),
    ).toBe('no usage recorded')
  })

  it('usage is read once per distinct project; a selected project filters the list', async () => {
    seedAuth([
      { id: 'prj_billing', name: 'Billing', role: 'developer' },
      { id: 'prj_atlas', name: 'Atlas', role: 'tech_lead' },
    ])
    const hits: string[] = []
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE, WAITING, OFF])),
      usageByProject(
        {
          prj_billing: [usage({})],
          prj_atlas: [usage({ scope_id: 'ses_wait_01', used: 1, limit: 4 })],
        },
        hits,
      ),
    )
    const auth = useAuthStore()
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    expect([...hits].sort()).toEqual(['prj_atlas', 'prj_billing'])
    expect(w.findAll('[data-testid^="agent-session-"]')).toHaveLength(3)

    auth.selectedProjectId = 'prj_atlas'
    await flushPromises()
    await flushPromises()
    expect(w.findAll('[data-testid^="agent-session-"]')).toHaveLength(1)
    expect(w.find('[data-testid="agent-session-ses_wait_01"]').exists()).toBe(true)
    expect(w.find('[data-testid="agent-session-ses_live_01"]').exists()).toBe(false)
  })

  it('behalf names come from /people and the projects; an unreadable directory leaves ids', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE])),
      usageByProject({}),
      http.get('*/api/v1/people', () => peopleOk()),
    )
    const named = mount(ConnectedAgentsView)
    await flushPromises()
    expect(
      named
        .get('[data-testid="agent-session-ses_live_01"]')
        .get('[data-testid="session-behalf"]')
        .text(),
    ).toBe('on behalf of Ann')

    server.use(http.get('*/api/v1/people', () => HttpResponse.error()))
    const bare = mount(ConnectedAgentsView)
    await flushPromises()
    expect(
      bare
        .get('[data-testid="agent-session-ses_live_01"]')
        .get('[data-testid="session-behalf"]')
        .text(),
    ).toBe('on behalf of usr_ann_01')
  })

  it('loading, empty and a failed list read carry their three lines', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', async () => {
        await new Promise((r) => setTimeout(r, 80))
        return listOk([])
      }),
      usageByProject({}),
    )
    const loading = mount(ConnectedAgentsView)
    await nextTick()
    expect(loading.get('[data-testid="agents-loading"]').text()).toBe('Loading agent sessions…')
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(loading.find('[data-testid="agents-loading"]').exists()).toBe(false)
    expect(loading.get('[data-testid="agents-empty"]').text()).toBe(
      'No agent sessions connected yet.',
    )

    server.use(
      http.get('*/api/v1/agent-connections', () =>
        HttpResponse.json(
          { detail: 'The gateway refused the read', title: 'internal' },
          { status: 500 },
        ),
      ),
    )
    const failed = mount(ConnectedAgentsView)
    await flushPromises()
    expect(failed.get('[data-testid="agents-error"]').text()).toBe('The gateway refused the read')
    expect(failed.find('[data-testid="agents-loading"]').exists()).toBe(false)
    expect(failed.find('[data-testid="agents-empty"]').exists()).toBe(false)
  })

  it('a failed usage read never hides the list; the row reads usage unavailable', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE, WAITING])),
      http.get('*/data/v1/quotas/usage', () =>
        HttpResponse.json({ detail: 'counters offline', title: 'internal' }, { status: 500 }),
      ),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    expect(w.find('[data-testid="agent-session-ses_live_01"]').exists()).toBe(true)
    expect(w.find('[data-testid="agent-session-ses_wait_01"]').exists()).toBe(true)
    expect(
      w
        .get('[data-testid="agent-session-ses_live_01"]')
        .get('[data-testid="session-quotas"]')
        .text(),
    ).toBe('usage unavailable')
  })

  it('revoke replaces the row from the answer and toasts the recall promise', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE])),
      usageByProject({ prj_billing: [usage({})] }),
      http.delete('*/api/v1/agent-connections/ses_live_01', () =>
        HttpResponse.json(
          session({ id: 'ses_live_01', state: 'revoked', revoked_at: todayAt(18, 0) }),
        ),
      ),
    )
    const ui = useUiStore()
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    await w.get('[data-testid="revoke-session-ses_live_01"]').trigger('click')
    await flushPromises()

    const row = w.get('[data-testid="agent-session-ses_live_01"]')
    expect(row.classes()).toContain('is-off')
    expect(row.get('[data-testid="session-state"]').text()).toBe('● revoked')
    expect(row.find('[data-testid^="revoke-session-"]').exists()).toBe(false)
    expect(ui.toasts.at(-1)?.msg).toBe(
      'ses_live_01 revoked · its claims return to the board; its Brain edits stay and can be reverted',
    )
  })

  it('a failed or rejected revoke toasts, keeps the row and re-enables the button', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE])),
      usageByProject({}),
      http.delete('*/api/v1/agent-connections/ses_live_01', () =>
        HttpResponse.json(
          { detail: 'the gateway refused the revoke', title: 'internal' },
          { status: 500 },
        ),
      ),
    )
    const ui = useUiStore()
    const w = mount(ConnectedAgentsView)
    await flushPromises()
    await w.get('[data-testid="revoke-session-ses_live_01"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the revoke')
    expect(
      w
        .get('[data-testid="agent-session-ses_live_01"]')
        .get('[data-testid="session-state"]')
        .text(),
    ).toBe('● live')
    expect(
      w.get('[data-testid="revoke-session-ses_live_01"]').attributes('disabled'),
    ).toBeUndefined()

    server.use(http.delete('*/api/v1/agent-connections/ses_live_01', () => HttpResponse.error()))
    const rejected = mount(ConnectedAgentsView)
    await flushPromises()
    await rejected.get('[data-testid="revoke-session-ses_live_01"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not revoke session')
    expect(
      rejected.get('[data-testid="revoke-session-ses_live_01"]').attributes('disabled'),
    ).toBeUndefined()
  })

  it('a late usage answer for a previous selected project never lands', async () => {
    seedAuth([
      { id: 'prj_billing', name: 'Billing', role: 'developer' },
      { id: 'prj_atlas', name: 'Atlas', role: 'tech_lead' },
    ])
    // The first round's billing read is slow and holds that whole round back;
    // its atlas answer (3 / 4) differs from the later read's (1 / 4).
    let atlasReads = 0
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE, WAITING])),
      http.get('*/data/v1/quotas/usage', async ({ request }) => {
        const project = new URL(request.url).searchParams.get('project')
        if (project === 'prj_billing') {
          await new Promise((r) => setTimeout(r, 120))
          return HttpResponse.json({ project, items: [usage({ used: 9, limit: 9 })] })
        }
        atlasReads += 1
        const used = atlasReads === 1 ? 3 : 1
        return HttpResponse.json({
          project,
          items: [usage({ scope_id: 'ses_wait_01', used, limit: 4 })],
        })
      }),
    )
    const auth = useAuthStore()
    const w = mount(ConnectedAgentsView)
    await flushPromises()

    auth.selectedProjectId = 'prj_atlas'
    await flushPromises()
    await new Promise((r) => setTimeout(r, 200))
    await flushPromises()

    expect(
      w
        .get('[data-testid="agent-session-ses_wait_01"]')
        .get('[data-testid="quota-claims_open"]')
        .text(),
    ).toContain('1 / 4')
  })

  it('Connect over MCP reads its pill groups with pressed states', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([])),
      usageByProject({}),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()
    await w.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()
    const panel = w.get('[data-testid="connect-agent-panel"]')
    expect(panel.text()).toContain('Connect over MCP')
    expect(panel.text()).toContain('Role · locked for every session')

    for (const value of ['claude_code', 'codex_cli', 'cursor', 'mcp_client']) {
      expect(panel.find(`[data-testid="connect-client-${value}"]`).exists()).toBe(true)
    }
    expect(panel.get('[data-testid="connect-client-claude_code"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(panel.get('[data-testid="connect-client-cursor"]').attributes('aria-pressed')).toBe(
      'false',
    )

    expect(panel.get('[data-testid="connect-behalf-me"]').text()).toBe('Me (Dana)')
    expect(panel.get('[data-testid="connect-behalf-project"]').text()).toBe('Billing')

    for (const role of ['researcher', 'builder', 'reviewer', 'auditor', 'coordinator']) {
      expect(panel.find(`[data-testid="connect-role-${role}"]`).exists()).toBe(true)
    }
    expect(panel.get('[data-testid="connect-role-builder"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(w.find('[data-testid^="connect-project-"]').exists()).toBe(false)

    await panel.get('[data-testid="connect-role-reviewer"]').trigger('click')
    await flushPromises()
    expect(panel.get('[data-testid="connect-role-reviewer"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(panel.get('[data-testid="connect-role-builder"]').attributes('aria-pressed')).toBe(
      'false',
    )
    expect(panel.get('[data-testid="connect-role-tools"]').text()).toContain('✓ board.read')
    expect(panel.get('[data-testid="connect-role-tools"]').text()).toContain('✓ review.comment')
  })

  it('connect-project pills appear with several projects and rename the behalf pill', async () => {
    seedAuth([
      { id: 'prj_billing', name: 'Billing', role: 'developer' },
      { id: 'prj_atlas', name: 'Atlas', role: 'tech_lead' },
    ])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([])),
      usageByProject({}),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()
    await w.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-testid="connect-project-prj_billing"]').exists()).toBe(true)
    expect(w.find('[data-testid="connect-project-prj_atlas"]').exists()).toBe(true)
    expect(w.get('[data-testid="connect-behalf-project"]').text()).toBe('Billing')
    await w.get('[data-testid="connect-project-prj_atlas"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="connect-behalf-project"]').text()).toBe('Atlas')

    const auth = seedAuth(
      [
        { id: 'prj_billing', name: 'Billing', role: 'developer' },
        { id: 'prj_atlas', name: 'Atlas', role: 'tech_lead' },
      ],
      'prj_billing',
    )
    void auth
    const pinned = mount(ConnectedAgentsView)
    await flushPromises()
    await pinned.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()
    expect(pinned.find('[data-testid^="connect-project-"]').exists()).toBe(false)
  })

  it('the family prefills per client, resets on change and refuses an empty submit', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    const posts: unknown[] = []
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([])),
      usageByProject({}),
      http.post('*/api/v1/agent-connections', () => {
        posts.push(1)
        return HttpResponse.json({ session: NEW, command: 'kroker connect' }, { status: 201 })
      }),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()
    await w.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()

    const family = w.get('[data-testid="connect-family"]')
    expect((family.element as HTMLInputElement).value).toBe('claude')
    await w.get('[data-testid="connect-client-codex_cli"]').trigger('click')
    expect((family.element as HTMLInputElement).value).toBe('gpt')
    await w.get('[data-testid="connect-client-cursor"]').trigger('click')
    expect((family.element as HTMLInputElement).value).toBe('')

    await w.get('[data-testid="connect-submit"]').trigger('submit')
    await flushPromises()
    expect(w.get('[data-testid="connect-error"]').text()).toBe('Enter the model family.')
    expect(posts).toHaveLength(0)
  })

  it('Create connection posts once, answers with the command and fronts the new row', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([LIVE])),
      usageByProject({ prj_billing: [usage({})] }),
      http.post('*/api/v1/agent-connections', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(
          { session: NEW, command: 'kroker connect --gateway gw_local --token krk_ses_new_01' },
          { status: 201 },
        )
      }),
    )
    const writes: string[] = []
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: (t: string) => Promise.resolve(writes.push(t)) },
      configurable: true,
    })
    const ui = useUiStore()
    const w = mount(ConnectedAgentsView)
    await flushPromises()
    await w.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-testid="command-hint"]').text()).toBe(
      'The command is shown once, after Create connection.',
    )
    expect(w.find('[data-testid="created-command-banner"]').exists()).toBe(false)

    await w.get('[data-testid="connect-submit"]').trigger('submit')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({
      client: 'claude_code',
      on_behalf_of: 'usr_dana_01',
      role: 'builder',
      project: { id: 'prj_billing', name: 'Billing' },
      model_family: 'claude',
    })
    expect(w.get('[data-testid="created-command-banner"]').text()).toContain(
      'kroker connect --gateway gw_local --token krk_ses_new_01',
    )
    const first = w.findAll('[data-testid^="agent-session-"]')[0]
    expect(first.get('[data-testid="session-id"]').text()).toBe('ses_new_01')
    expect(ui.toasts.at(-1)?.msg).toBe('Connected · role builder locked')
    expect(w.get('[data-testid="connect-agent-panel"]').exists()).toBe(true)

    await w.get('[data-testid="connect-copy"]').trigger('click')
    await flushPromises()
    expect(writes).toEqual(['kroker connect --gateway gw_local --token krk_ses_new_01'])
  })

  it('a failed or rejected create reads the error and re-enables the button', async () => {
    seedAuth([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/agent-connections', () => listOk([])),
      usageByProject({}),
      http.post('*/api/v1/agent-connections', () =>
        HttpResponse.json(
          { detail: 'a client outside the four', title: 'validation' },
          { status: 422 },
        ),
      ),
    )
    const w = mount(ConnectedAgentsView)
    await flushPromises()
    await w.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="connect-submit"]').trigger('submit')
    await flushPromises()
    expect(w.get('[data-testid="connect-error"]').text()).toContain('a client outside the four')
    expect(w.get('[data-testid="connect-submit"]').attributes('disabled')).toBeUndefined()

    server.use(http.post('*/api/v1/agent-connections', () => HttpResponse.error()))
    const rejected = mount(ConnectedAgentsView)
    await flushPromises()
    await rejected.get('[data-testid="connect-toggle"]').trigger('click')
    await flushPromises()
    await rejected.get('[data-testid="connect-submit"]').trigger('submit')
    await flushPromises()
    expect(rejected.get('[data-testid="connect-error"]').text()).toBe(
      'Could not create agent connection.',
    )
    expect(rejected.get('[data-testid="connect-submit"]').attributes('disabled')).toBeUndefined()
  })
})
