import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsBrainSpaces from './SettingsBrainSpaces.vue'
import SettingsQuotas from './SettingsQuotas.vue'

// T1907 RED: the Brain spaces matrix and the quotas table (v14 §13.1;
// FR-BRN-014, FR-GW-020/021, FR-X-018; P:937-965). No inputs, no Save
// buttons, no checkboxes: every click saves at once against the read's
// ETag; a protected space reads 'read 🔒' to every role and never edits.

const server = useMswServer()

const ROLE_PERMISSIONS = {
  researcher: { read: true, write: false },
  builder: { read: true, write: true },
  reviewer: { read: true, write: false },
  auditor: { read: false, write: false },
  coordinator: { read: true, write: true },
}

const SPACES = {
  items: [
    {
      id: 'spc_specs',
      project: { id: 'prj_billing', name: 'Billing' },
      name: 'Specs',
      protected: false,
      cap_mb: 200,
      role_permissions: ROLE_PERMISSIONS,
      etag: '"spc-1"',
    },
    {
      id: 'spc_lab_rules',
      project: { id: 'prj_billing', name: 'Billing' },
      name: 'Lab rules',
      protected: true,
      cap_mb: null,
      role_permissions: {
        researcher: { read: true, write: false },
        builder: { read: true, write: false },
        reviewer: { read: true, write: false },
        auditor: { read: true, write: false },
        coordinator: { read: true, write: false },
      },
      etag: '"spc-lab"',
    },
  ],
  page: { next_cursor: null },
}

const QUOTAS = {
  items: [
    { scope: 'agent_session.claims_open', limit: 5, value: 3 },
    { scope: 'agent_session.tokens_per_day', limit: 6000000, value: 5000000 },
    { scope: 'swarm.budget_usd', limit: 80, value: 40 },
    { scope: 'project_day.brain_storage_mb', limit: 1000, value: 500 },
  ],
  etag: '"quotas-1"',
}

const USAGE = {
  project: 'prj_billing',
  items: [
    { scope: 'session', scope_id: 'ses_1', counter: 'claims_open', used: 2, limit: 3 },
    {
      scope: 'session',
      scope_id: 'ses_2',
      counter: 'tokens_per_day',
      used: 3200000,
      limit: 5000000,
    },
    { scope: 'swarm', scope_id: 'sw_1', counter: 'budget_usd', used: 12, limit: 40 },
  ],
}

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

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockBrain(over: { spaces?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/brain/spaces', () =>
      over.spaces === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.spaces ?? SPACES) as never),
    ),
  )
}

function mockQuotas(over: { quotas?: unknown; usage?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/projects/prj_billing/quotas', () =>
      over.quotas === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : new HttpResponse(JSON.stringify((over.quotas ?? QUOTAS) as never), {
            status: 200,
            headers: { ETag: '"quotas-1"' },
          }),
    ),
    http.get('*/data/v1/quotas/usage', () =>
      over.usage === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.usage ?? USAGE) as never),
    ),
  )
}

describe('SettingsBrainSpaces', () => {
  it('the heading names the matrix; the head reads the space names in server order', async () => {
    await seed('owner')
    mockBrain()
    const w = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    expect(w.get('[data-testid="settings-brain-spaces"]').text()).toContain('Brain spaces')
    expect(w.get('[data-testid="settings-brain-spaces"]').text()).toContain(
      'what each agent role may do in each space · the gateway enforces it per session',
    )
    const head = w.get('[data-testid="brain-head"]')
    expect(head.text()).toContain('Agent role')
    expect(head.text()).toContain('Specs')
    expect(head.text()).toContain('Lab rules')

    const roles = w.findAll('[data-testid^="brain-row-"]').map((r) => r.attributes('data-testid'))
    expect(roles).toEqual([
      'brain-row-researcher',
      'brain-row-builder',
      'brain-row-reviewer',
      'brain-row-auditor',
      'brain-row-coordinator',
    ])
  })

  it('a cell reads its access; the protected space reads locked for every role', async () => {
    await seed('owner')
    mockBrain()
    const w = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const write = w.get('[data-testid="space-spc_specs-builder"]')
    expect(write.text()).toBe('write')
    expect(write.attributes('aria-label')).toBe('builder · Specs: write')
    expect(w.get('[data-testid="space-spc_specs-researcher"]').text()).toBe('read')
    expect(w.get('[data-testid="space-spc_specs-auditor"]').text()).toBe('—')

    const locked = w.get('[data-testid="space-spc_lab_rules-builder"]')
    expect(locked.text()).toBe('read 🔒')
    expect((locked.element as HTMLButtonElement).disabled).toBe(true)
    expect(locked.attributes('title')).toBe('Lab rules are read-only to every agent role')
  })

  it('a click writes the whole role_permissions with the space’s etag and replaces the space', async () => {
    await seed('owner')
    mockBrain()
    const ui = useUiStore()
    const w = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const puts: Array<{ ifMatch: string | null; body: Record<string, unknown> }> = []
    server.use(
      http.put('*/api/v1/brain/spaces/spc_specs', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return HttpResponse.json({
          ...SPACES.items[0],
          role_permissions: {
            ...ROLE_PERMISSIONS,
            reviewer: { read: true, write: true },
          },
          etag: '"spc-2"',
        })
      }),
    )
    await w.get('[data-testid="space-spc_specs-reviewer"]').trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"spc-1"')
    expect(puts[0].body.role_permissions).toEqual({
      ...ROLE_PERMISSIONS,
      reviewer: { read: true, write: true },
    })
    expect(puts[0].body.cap_mb).toBe(200)
    expect(ui.toasts.at(-1)?.msg).toBe('Saved Specs permissions')
    // the space is replaced: the reviewer now writes
    expect(w.get('[data-testid="space-spc_specs-reviewer"]').text()).toBe('write')

    server.use(
      http.put('*/api/v1/brain/spaces/spc_specs', () => {
        throw new Error('network gone')
      }),
    )
    await w.get('[data-testid="space-spc_specs-reviewer"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not save the space')
  })

  it('the note, the error and the read-only controls for a non-manager', async () => {
    await seed('owner')
    mockBrain()
    const w = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.get('[data-testid="brain-note"]').text()).toBe(
      'No agent role can write scores, statuses or verdicts anywhere: those live in the system zone, outside Brain. Lab rules stay read-only to every role.',
    )
    w.unmount()

    mockBrain({ spaces: 'fail' })
    const failed = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(failed.get('[data-testid="brain-spaces-error"]').text()).toBe(
      'The Brain spaces could not be loaded.',
    )
    failed.unmount()

    await seed('developer')
    mockBrain()
    const plain = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(
      (plain.get('[data-testid="space-spc_specs-builder"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    plain.unmount()

    await seed('owner', 'agent_session')
    mockBrain()
    const agent = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(
      (agent.get('[data-testid="space-spc_specs-builder"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    agent.unmount()
  })

  it('a late answer for a previous project never replaces the current one', async () => {
    await seed('owner')
    server.use(
      http.get('*/api/v1/brain/spaces', async ({ request }) => {
        if (new URL(request.url).searchParams.get('project') !== 'prj_ops') {
          await new Promise((r) => setTimeout(r, 60))
          return HttpResponse.json(SPACES as never)
        }
        return HttpResponse.json({
          items: [{ ...SPACES.items[0], id: 'spc_ops', name: 'Ops notes' }],
          page: { next_cursor: null },
        })
      }),
    )
    const w = mount(SettingsBrainSpaces, { props: { projectId: 'prj_billing' } })
    await w.setProps({ projectId: 'prj_ops' })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(w.find('[data-testid="space-spc_specs-builder"]').exists()).toBe(false)
    expect(w.find('[data-testid="space-spc_ops-builder"]').exists()).toBe(true)
  })
})

describe('SettingsQuotas', () => {
  it('the head reads Scope, Limit, Value, Used today; one row per wire scope', async () => {
    await seed('owner')
    mockQuotas()
    const w = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const head = w.get('[data-testid="quotas-head"]')
    for (const cell of ['Scope', 'Limit', 'Value', 'Used today']) {
      expect(head.text()).toContain(cell)
    }
    const scopes = w.findAll('[data-testid^="quota-row-"]').map((r) => r.attributes('data-testid'))
    expect(scopes).toEqual([
      'quota-row-agent_session.claims_open',
      'quota-row-agent_session.tokens_per_day',
      'quota-row-swarm.budget_usd',
      'quota-row-project_day.brain_storage_mb',
    ])
    const claims = w.get('[data-testid="quota-row-agent_session.claims_open"]')
    expect(claims.text()).toContain('Per agent session')
    expect(claims.text()).toContain('Claims open at once')
    expect(claims.text()).toContain('3')
  })

  it('the value reads formatted; a manager clicks to cycle with the whole set written', async () => {
    await seed('owner')
    mockQuotas()
    const ui = useUiStore()
    const w = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    expect(w.get('[data-testid="quota-value-agent_session.tokens_per_day"]').text()).toBe('5M')
    expect(w.get('[data-testid="quota-value-swarm.budget_usd"]').text()).toBe('$40')
    expect(w.get('[data-testid="quota-value-project_day.brain_storage_mb"]').text()).toBe('500 MB')

    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    server.use(
      http.put('*/api/v1/projects/prj_billing/quotas', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return new HttpResponse(
          JSON.stringify({
            items: QUOTAS.items.map((q) =>
              q.scope === 'agent_session.claims_open' ? { ...q, value: 5 } : q,
            ),
            etag: '"quotas-2"',
          }),
          { status: 200, headers: { ETag: '"quotas-2"' } },
        )
      }),
    )
    await w.get('[data-testid="quota-value-agent_session.claims_open"]').trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"quotas-1"')
    expect(puts[0].body).toEqual({
      items: [
        { scope: 'agent_session.claims_open', limit: 5, value: 5 },
        { scope: 'agent_session.tokens_per_day', limit: 6000000, value: 5000000 },
        { scope: 'swarm.budget_usd', limit: 80, value: 40 },
        { scope: 'project_day.brain_storage_mb', limit: 1000, value: 500 },
      ],
    })
    expect(ui.toasts.at(-1)?.msg).toBe('Project quotas saved')
    expect(w.get('[data-testid="quota-value-agent_session.claims_open"]').text()).toBe('5')
  })

  it('used reads used of cap, formatted; without usage it reads not recorded', async () => {
    await seed('owner')
    mockQuotas()
    const w = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    expect(w.get('[data-testid="quota-used-agent_session.claims_open"]').text()).toBe('2 of 3')
    expect(w.get('[data-testid="quota-used-agent_session.tokens_per_day"]').text()).toBe(
      '3.2M of 5M',
    )
    expect(w.get('[data-testid="quota-used-swarm.budget_usd"]').text()).toBe('$12 of $40')
    expect(w.get('[data-testid="quota-used-project_day.brain_storage_mb"]').text()).toBe(
      'not recorded',
    )
    w.unmount()

    mockQuotas({ usage: 'fail' })
    const failed = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(failed.get('[data-testid="quota-used-agent_session.claims_open"]').text()).toBe(
      'not recorded',
    )
    failed.unmount()
  })

  it('the note, the error, the plain cells for an agent, and the 412 re-read', async () => {
    await seed('owner')
    mockQuotas()
    const ui = useUiStore()
    let reads = 0
    server.use(
      http.get('*/api/v1/projects/prj_billing/quotas', () => {
        reads += 1
        return new HttpResponse(JSON.stringify(QUOTAS as never), {
          status: 200,
          headers: { ETag: '"quotas-1"' },
        })
      }),
      http.put('*/api/v1/projects/prj_billing/quotas', () =>
        HttpResponse.json({ detail: 'stale' }, { status: 412 }),
      ),
    )
    const w = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.get('[data-testid="quotas-note"]').text()).toBe(
      'The agent gateway counts quotas per session. Lab quota is spent only after the anti-gaming gates pass. An agent over a quota gets “wait”, not an error to retry.',
    )
    const readsOnLoad = reads
    await w.get('[data-testid="quota-value-agent_session.claims_open"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Changed elsewhere. Reloaded.')
    expect(reads).toBeGreaterThan(readsOnLoad)
    w.unmount()

    mockQuotas({ quotas: 'fail' })
    const failed = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(failed.get('[data-testid="quotas-error"]').text()).toBe(
      'The quotas could not be loaded.',
    )
    failed.unmount()

    await seed('owner', 'agent_session')
    mockQuotas()
    const agent = mount(SettingsQuotas, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    // an agent reads plain text, not a button
    expect(agent.get('[data-testid="quota-value-agent_session.claims_open"]').element.tagName).toBe(
      'SPAN',
    )
    agent.unmount()
  })
})
