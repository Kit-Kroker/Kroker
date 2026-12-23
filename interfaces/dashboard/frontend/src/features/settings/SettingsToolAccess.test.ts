import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsModelRouting from './SettingsModelRouting.vue'
import SettingsToolAccess from './SettingsToolAccess.vue'

// T1907 RED: Agent access — the tool matrix (v14 §13.1; FR-CON-005,
// FR-X-018; P:919-936). One button per agent role × tool; a click writes
// the whole matrix with the read's etag; Stripe cycles test mode only.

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

const ACCESS = {
  items: [
    { agent_role: 'builder', tool: 'github', level: 'write' },
    { agent_role: 'builder', tool: 'stripe', level: 'none' },
    { agent_role: 'reviewer', tool: 'github', level: 'read' },
  ],
  etag: '"access-1"',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockAccess(over: { access?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/projects/prj_billing/agent-access', () =>
      over.access === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.access ?? ACCESS) as never),
    ),
  )
}

describe('SettingsToolAccess', () => {
  it('the head names the role column and the tools; cells read their level', async () => {
    await seed('owner')
    mockAccess()
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const head = w.get('[data-testid="access-head"]')
    expect(head.text()).toContain('Agent role')
    expect(head.text()).toContain('GitHub')
    expect(head.text()).toContain('Stripe')

    const rows = w.findAll('[data-testid^="access-row-"]')
    expect(rows.map((r) => r.attributes('data-testid'))).toEqual([
      'access-row-builder',
      'access-row-reviewer',
    ])

    const cell = rows[0].get('[data-testid="access-builder-github"]')
    expect(cell.text()).toBe('write')
    expect(cell.attributes('data-level')).toBe('write')
    expect(cell.attributes('aria-label')).toBe('builder · GitHub: write')

    const empty = rows[0].get('[data-testid="access-builder-figma"]')
    expect(empty.text()).toBe('—')
    expect(empty.attributes('data-level')).toBe('none')
  })

  it('a click writes the whole matrix with the read’s etag and takes the answer', async () => {
    await seed('owner')
    mockAccess()
    const ui = useUiStore()
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()

    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    server.use(
      http.put('*/api/v1/projects/prj_billing/agent-access', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return HttpResponse.json({
          items: [
            { agent_role: 'builder', tool: 'github', level: 'write' },
            { agent_role: 'builder', tool: 'stripe', level: 'test' },
            { agent_role: 'reviewer', tool: 'github', level: 'read' },
          ],
          etag: '"access-2"',
        })
      }),
    )
    await w.get('[data-testid="access-builder-stripe"]').trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"access-1"')
    expect(puts[0].body).toEqual({
      items: [
        { agent_role: 'builder', tool: 'github', level: 'write' },
        { agent_role: 'builder', tool: 'stripe', level: 'test' },
        { agent_role: 'reviewer', tool: 'github', level: 'read' },
      ],
    })
    expect(ui.toasts.at(-1)?.msg).toBe('Agent access updated')
    // the answer is taken; the next write carries the new etag
    expect(w.get('[data-testid="access-builder-stripe"]').text()).toBe('test')
    await w.get('[data-testid="access-builder-stripe"]').trigger('click')
    await flushPromises()
    expect(puts).toHaveLength(2)
    expect(puts[1].ifMatch).toBe('"access-2"')
    expect((puts[1].body as { items: unknown }).items).toEqual(ACCESS.items) // test -> none
  })

  it('a refusal keeps the old level and toasts; 412 re-reads', async () => {
    await seed('owner')
    mockAccess()
    const ui = useUiStore()
    let reads = 0
    server.use(
      http.get('*/api/v1/projects/prj_billing/agent-access', () => {
        reads += 1
        return HttpResponse.json(ACCESS as never)
      }),
      http.put('*/api/v1/projects/prj_billing/agent-access', () => {
        throw new Error('network gone')
      }),
    )
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    await w.get('[data-testid="access-builder-stripe"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not change the access')
    expect(w.get('[data-testid="access-builder-stripe"]').text()).toBe('—') // the old value stays

    server.use(
      http.put('*/api/v1/projects/prj_billing/agent-access', () =>
        HttpResponse.json({ detail: 'stale' }, { status: 412 }),
      ),
    )
    const readsOnLoad = reads
    await w.get('[data-testid="access-builder-stripe"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Changed elsewhere. Reloaded.')
    expect(reads).toBeGreaterThan(readsOnLoad)
  })

  it('the note carries the manager prefix only for a manager', async () => {
    await seed('owner')
    mockAccess()
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.get('[data-testid="access-note"]').text()).toBe(
      'Click a cell to change it. Stripe allows test mode only: live keys stay in the hosting secret store. Every agent gets a short-lived, per-run token for exactly what is granted here.',
    )
    w.unmount()

    await seed('developer')
    mockAccess()
    const plain = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(plain.get('[data-testid="access-note"]').text()).toBe(
      'Stripe allows test mode only: live keys stay in the hosting secret store. Every agent gets a short-lived, per-run token for exactly what is granted here.',
    )
    // a non-manager's cells are disabled
    expect(
      (plain.get('[data-testid="access-builder-github"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    plain.unmount()
  })

  it('the empty and the failed matrix read on their own', async () => {
    await seed('owner')
    mockAccess({ access: { items: [], etag: '"access-0"' } })
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.get('[data-testid="access-empty"]').text()).toBe('No grants yet.')
    w.unmount()

    mockAccess({ access: 'fail' })
    const failed = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(failed.get('[data-testid="access-error"]').text()).toBe(
      'The agent access matrix could not be loaded.',
    )
    failed.unmount()
  })

  it('an agent principal sees the matrix with every cell disabled', async () => {
    await seed('owner', 'agent_session')
    mockAccess()
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    const cell = w.get('[data-testid="access-builder-github"]')
    expect((cell.element as HTMLButtonElement).disabled).toBe(true)
    expect(w.get('[data-testid="access-note"]').text()).not.toContain('Click a cell')
  })

  it('a late answer for a previous project never replaces the current one', async () => {
    await seed('owner')
    server.use(
      http.get('*/api/v1/projects/prj_billing/agent-access', async () => {
        await new Promise((r) => setTimeout(r, 60))
        return HttpResponse.json(ACCESS as never)
      }),
      http.get('*/api/v1/projects/prj_ops/agent-access', () =>
        HttpResponse.json({
          items: [{ agent_role: 'auditor', tool: 'linear', level: 'comment' }],
          etag: '"access-ops"',
        }),
      ),
    )
    const w = mount(SettingsToolAccess, { props: { projectId: 'prj_billing' } })
    await w.setProps({ projectId: 'prj_ops' })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(
      w.findAll('[data-testid^="access-row-"]').map((r) => r.attributes('data-testid')),
    ).toEqual(['access-row-auditor'])
  })
})

describe('SettingsModelRouting', () => {
  it('the routing table and the ADR-6 findings line render', async () => {
    await seed('owner')
    server.use(
      http.get('*/api/v1/models/routing', () =>
        HttpResponse.json({
          items: [{ role: 'developer', model: 'glm', source: 'zai' }],
          check: {
            ok: false,
            findings: [{ role: 'developer', detail: 'the family has no coverage' }],
          },
          etag: '"rt-1"',
        }),
      ),
    )
    const w = mount(SettingsModelRouting, { props: { projectId: 'prj_billing' } })
    await flushPromises()
    expect(w.get('[data-testid="routing-table"]').exists()).toBe(true)
    expect(w.text()).toContain('ADR-6')
    expect(w.text()).toContain('the family has no coverage')
  })
})
