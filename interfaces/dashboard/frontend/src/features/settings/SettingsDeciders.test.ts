import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsDeciders from './SettingsDeciders.vue'

// T1906 RED: Settings → Who decides (v14 §13.1; FR-ID-020..024, FR-X-018).
// One row per decision kind in server order — the role (a select for a
// manager, without viewer), the people holding it, the surfaces it reaches
// — the whole table written back with the read's ETag.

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

const DECIDERS = {
  project_id: 'prj_billing',
  mappings: [
    { decision_kind: 'gate.plan', role: 'tech_lead' },
    { decision_kind: 'gate.merge', role: 'owner' },
  ],
}

const MEMBERS = {
  items: [
    {
      id: 'mem_1',
      person: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
      role: 'owner',
    },
    {
      id: 'mem_2',
      person: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      role: 'tech_lead',
    },
    {
      id: 'mem_3',
      person: { id: 'usr_finn', kind: 'person', display_name: 'Finn' },
      role: 'tech_lead',
    },
  ],
  next_cursor: null,
}

const BINDINGS = {
  items: [
    { connection: 'con_github', kind: 'github', resource: 'kroker/api' },
    { connection: 'con_slack', kind: 'slack', resource: '#kroker-alerts' },
  ],
  etag: '"bind-1"',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockDeciders(over: { deciders?: unknown; members?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/projects/prj_billing/deciders', () =>
      over.deciders === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : new HttpResponse(JSON.stringify((over.deciders ?? DECIDERS) as never), {
            status: 200,
            headers: { ETag: over.deciders === 'return' ? '"dec-2"' : '"dec-1"' },
          }),
    ),
    http.get('*/api/v1/projects/prj_billing/members', () =>
      over.members === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json(MEMBERS as never),
    ),
    http.get('*/api/v1/projects/prj_billing/bindings', () => HttpResponse.json(BINDINGS as never)),
  )
}

describe('SettingsDeciders', () => {
  it('the head and one row per kind in server order, with people and routes', async () => {
    await seed('owner')
    mockDeciders()
    const w = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const head = w.get('[data-testid="deciders-head"]')
    for (const cell of ['Decision', 'Role', 'People', 'Reaches them in']) {
      expect(head.text()).toContain(cell)
    }
    const rows = w.findAll('[data-testid^="decider-gate."]')
    expect(rows.map((r) => r.attributes('data-testid'))).toEqual([
      'decider-gate.plan',
      'decider-gate.merge',
    ])

    const plan = w.get('[data-testid="decider-gate.plan"]')
    expect(plan.text()).toContain('gate.plan')
    expect(plan.get('[data-testid="decider-people-gate.plan"]').text()).toContain('Tess')
    expect(plan.get('[data-testid="decider-route-gate.plan"]').text()).toContain('Inbox · chat')
    expect(plan.get('[data-testid="decider-route-gate.plan"]').text()).toContain(
      'Slack #kroker-alerts',
    )
  })

  it('a manager chooses from a select without viewer; nobody holds reads its line', async () => {
    await seed('owner')
    mockDeciders({
      deciders: {
        project_id: 'prj_billing',
        mappings: [{ decision_kind: 'gate.task', role: 'qa' }],
      },
    })
    const w = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const select = w.get('[data-testid="decider-role-gate.task"]')
    const values = Array.from((select.element as HTMLSelectElement).options).map((o) => o.value)
    expect(values).toContain('qa')
    expect(values).not.toContain('viewer') // FR-ID-022: a row never maps to Viewer
    expect(w.find('[data-testid="decider-nobody-gate.task"]').exists()).toBe(true)
    expect(w.get('[data-testid="decider-nobody-gate.task"]').text()).toBe('No one holds this role')
    expect(w.get('[data-testid="decider-role-gate.task"]').element.tagName).toBe('SELECT')
  })

  it('choosing a role writes the whole table with the read’s ETag and takes the answer', async () => {
    await seed('owner')
    mockDeciders()
    const ui = useUiStore()
    const w = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    server.use(
      http.put('*/api/v1/projects/prj_billing/deciders', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return new HttpResponse(
          JSON.stringify({
            project_id: 'prj_billing',
            mappings: [
              { decision_kind: 'gate.plan', role: 'product_owner' },
              { decision_kind: 'gate.merge', role: 'owner' },
            ],
          }),
          { status: 200, headers: { ETag: '"dec-2"' } },
        )
      }),
    )
    await w.get('[data-testid="decider-role-gate.plan"]').setValue('product_owner')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"dec-1"')
    expect(puts[0].body).toEqual({
      mappings: [
        { decision_kind: 'gate.plan', role: 'product_owner' },
        { decision_kind: 'gate.merge', role: 'owner' },
      ],
    })
    expect(ui.toasts.at(-1)?.msg).toBe('Who decides updated')
    // the table takes the answer, and the next write carries the new ETag
    const select = w.get('[data-testid="decider-role-gate.plan"]')
    expect((select.element as HTMLSelectElement).value).toBe('product_owner')
    await select.setValue('tech_lead')
    await flushPromises()
    expect(puts).toHaveLength(2)
    expect(puts[1].ifMatch).toBe('"dec-2"')
  })

  it('a 412 toasts and re-reads; another refusal toasts the detail and restores the old role', async () => {
    await seed('owner')
    mockDeciders()
    const ui = useUiStore()
    let reads = 0
    server.use(
      http.get('*/api/v1/projects/prj_billing/deciders', () => {
        reads += 1
        return new HttpResponse(JSON.stringify(DECIDERS as never), {
          status: 200,
          headers: { ETag: '"dec-1"' },
        })
      }),
      http.put('*/api/v1/projects/prj_billing/deciders', () =>
        HttpResponse.json({ detail: 'stale' }, { status: 412 }),
      ),
    )
    const w = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    const readsOnLoad = reads
    await w.get('[data-testid="decider-role-gate.plan"]').setValue('product_owner')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Changed elsewhere. Reloaded.')
    expect(reads).toBeGreaterThan(readsOnLoad)

    server.use(
      http.put('*/api/v1/projects/prj_billing/deciders', () =>
        HttpResponse.json({ detail: 'A developer cannot answer gate.plan.' }, { status: 422 }),
      ),
    )
    await w.get('[data-testid="decider-role-gate.plan"]').setValue('developer')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('A developer cannot answer gate.plan.')
    expect(
      (w.get('[data-testid="decider-role-gate.plan"]').element as HTMLSelectElement).value,
    ).toBe('tech_lead') // the row shows the old role again
  })

  it('the note, the error and the not-recorded people', async () => {
    await seed('owner')
    mockDeciders({ members: 'fail' })
    const w = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.get('[data-testid="deciders-note"]').text()).toContain('The first decision wins')
    expect(w.get('[data-testid="decider-people-gate.plan"]').text()).toBe('not recorded')

    server.use(
      http.get('*/api/v1/projects/prj_billing/deciders', () =>
        HttpResponse.json({ detail: 'down' }, { status: 500 }),
      ),
    )
    const broken = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(broken.get('[data-testid="deciders-error"]').text()).toBe(
      'The decision routing could not be loaded.',
    )
    broken.unmount()
  })

  it('a non-manager and an agent read plain text roles', async () => {
    await seed('developer')
    mockDeciders()
    const w = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.find('[data-testid="decider-role-gate.plan"]').exists()).toBe(false)
    expect(w.get('[data-testid="decider-gate.plan"]').text()).toContain('Tech lead')
    w.unmount()

    await seed('owner', 'agent_session')
    mockDeciders()
    const agent = mount(SettingsDeciders, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(agent.find('[data-testid="decider-role-gate.plan"]').exists()).toBe(false)
  })
})
