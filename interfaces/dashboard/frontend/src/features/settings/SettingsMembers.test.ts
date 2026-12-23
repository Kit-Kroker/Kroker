import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsMembers from './SettingsMembers.vue'

// T1906 RED: Settings → Members (v14 §13.1; FR-ID-012..015, FR-X-018).
// One row per member — initials, the caller marked, the directory's title
// and projects (not recorded where it lacks them), the role, what the role
// decides — with the invite for a manager only.

const server = useMswServer()

const PROJECTS = [
  {
    project: { id: 'prj_billing', name: 'Billing' },
    description: 'Billing',
    role: 'owner' as const,
  },
]

async function seed(
  role: 'owner' | 'tech_lead' | 'developer' = 'owner',
  kind: 'person' | 'agent_session' = 'person',
) {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: {
          id: kind === 'agent_session' ? 'ses_agent' : 'usr_dana',
          kind,
          display_name: kind === 'agent_session' ? 'Agent' : 'Dana',
        },
        projects: [{ ...PROJECTS[0], role }],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  await useAuthStore().loadMe()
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
  ],
  next_cursor: null,
}

const DECIDERS = {
  project_id: 'prj_billing',
  mappings: [
    { decision_kind: 'gate.plan', role: 'tech_lead' },
    { decision_kind: 'gate.merge', role: 'owner' },
  ],
}

const PEOPLE = {
  items: [
    {
      id: 'usr_tess',
      email: 'tess@kroker.io',
      display_name: 'Tess',
      title: 'Staff engineer',
      projects: [
        { project: { id: 'prj_billing', name: 'Billing' }, role: 'tech_lead' },
        { project: { id: 'prj_ops', name: 'Ops' }, role: 'viewer' },
      ],
    },
    {
      id: 'usr_finn',
      email: 'finn@kroker.io',
      display_name: 'Finn',
      title: null,
      projects: [],
    },
  ],
  next_cursor: null,
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockMembers(over: { members?: unknown; deciders?: unknown; people?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/projects/prj_billing/members', () =>
      over.members === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.members ?? MEMBERS) as never),
    ),
    http.get('*/api/v1/projects/prj_billing/deciders', () =>
      over.deciders === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.deciders ?? DECIDERS) as never),
    ),
    http.get('*/api/v1/people', () =>
      over.people === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.people ?? PEOPLE) as never),
    ),
  )
}

describe('SettingsMembers', () => {
  it('a row reads initials, the caller marked, the directory line, role and decides', async () => {
    await seed('owner')
    mockMembers()
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    const rows = w.findAll('[data-testid="member-row"]')
    expect(rows).toHaveLength(2)
    const mine = rows[0]
    expect(mine.get('[data-testid="member-name"]').text()).toBe('Dana (you)')
    expect(mine.get('[data-testid="member-avatar"]').text()).toContain('D')
    expect(mine.get('[data-testid="member-role"]').text()).toBe('Owner')
    expect(mine.get('[data-testid="member-decides"]').text()).toBe('gate.merge')

    const tess = rows[1]
    expect(tess.get('[data-testid="member-name"]').text()).toBe('Tess')
    expect(tess.get('[data-testid="member-meta"]').text()).toContain('Staff engineer')
    expect(tess.get('[data-testid="member-meta"]').text()).toContain('Billing, Ops')
    expect(tess.get('[data-testid="member-role"]').text()).toBe('Tech lead')
    expect(tess.get('[data-testid="member-decides"]').text()).toBe('gate.plan')

    const change = tess.get('[data-testid="member-change-mem_2"]')
    expect((change.element as HTMLButtonElement).disabled).toBe(true)
    expect(change.attributes('title')).toBe(
      'Roles cannot be changed yet: the members list carries no version to write against.',
    )
  })

  it('a part the directory lacks reads not recorded', async () => {
    await seed('owner')
    mockMembers({
      members: {
        items: [
          {
            id: 'mem_2',
            person: { id: 'usr_finn', kind: 'person', display_name: 'Finn' },
            role: 'developer',
          },
        ],
        next_cursor: null,
      },
    })
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    const row = w.get('[data-testid="member-row"]')
    expect(row.get('[data-testid="member-meta"]').text()).toContain('not recorded')
  })

  it('a failed deciders read leaves decides not recorded', async () => {
    await seed('owner')
    mockMembers({ deciders: 'fail' })
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(w.get('[data-testid="member-row"]').get('[data-testid="member-decides"]').text()).toBe(
      'not recorded',
    )
  })

  it('the members read fails and empties on its own', async () => {
    await seed('owner')
    mockMembers({ members: 'fail' })
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(w.get('[data-testid="members-error"]').text()).toBe('The members could not be loaded.')
    expect(w.find('[data-testid="members-empty"]').exists()).toBe(false)

    server.use(
      http.get('*/api/v1/projects/prj_billing/members', () =>
        HttpResponse.json({ items: [], next_cursor: null }),
      ),
    )
    const w2 = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(w2.get('[data-testid="members-empty"]').text()).toBe('No members yet.')
  })

  it('a manager opens the invite, posts it with an idempotency key, and toasts', async () => {
    await seed('owner')
    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.post('*/api/v1/projects/prj_billing/members', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json({ id: 'mem_9' }, { status: 201 })
      }),
    )
    mockMembers()
    const ui = useUiStore()
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    expect(w.get('[data-testid="invite-open"]').text()).toBe('+ Invite to Billing')
    await w.get('[data-testid="invite-open"]').trigger('click')
    const form = w.get('[data-testid="invite-form"]')
    const roleSelect = form.get('[data-testid="invite-role"]')
    const options = (roleSelect.element as HTMLSelectElement).options
    const values = Array.from(options).map((o) => o.value)
    expect(values).toContain('tech_lead')
    expect(values).toContain('owner') // an Owner grants Owner (FR-ID-013)

    await form.get('[data-testid="invite-email"]').setValue('tess@kroker.io')
    await roleSelect.setValue('tech_lead')
    await form.trigger('submit')
    await flushPromises()
    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({ email: 'tess@kroker.io', role: 'tech_lead' })
    expect(ui.toasts.at(-1)?.msg).toBe('Invited tess@kroker.io as Tech lead')
    expect(w.find('[data-testid="invite-form"]').exists()).toBe(false)
  })

  it('only an owner sees the owner option; a refusal keeps the form and toasts', async () => {
    await seed('tech_lead')
    mockMembers()
    const ui = useUiStore()
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    await w.get('[data-testid="invite-open"]').trigger('click')
    const options = Array.from(
      (w.get('[data-testid="invite-role"]').element as HTMLSelectElement).options,
    ).map((o) => o.value)
    expect(options).not.toContain('owner')

    server.use(
      http.post('*/api/v1/projects/prj_billing/members', () =>
        HttpResponse.json({ detail: 'That email is already a member.' }, { status: 409 }),
      ),
    )
    await w.get('[data-testid="invite-email"]').setValue('tess@kroker.io')
    await w.get('[data-testid="invite-form"]').trigger('submit')
    await flushPromises()
    expect(w.find('[data-testid="invite-form"]').exists()).toBe(true)
    expect(ui.toasts.at(-1)?.msg).toBe('That email is already a member.')

    server.use(
      http.post('*/api/v1/projects/prj_billing/members', () => {
        throw new Error('network gone')
      }),
    )
    await w.get('[data-testid="invite-form"]').trigger('submit')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not send the invite')
  })

  it('a non-manager and an agent see no invite', async () => {
    await seed('developer')
    mockMembers()
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(w.find('[data-testid="invite-open"]').exists()).toBe(false)
    w.unmount()

    await seed('owner', 'agent_session')
    mockMembers()
    const agent = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(agent.find('[data-testid="invite-open"]').exists()).toBe(false)
  })

  it('a late answer for a previous project never replaces the current one', async () => {
    await seed('owner')
    mockMembers()
    server.use(
      http.get('*/api/v1/projects/prj_billing/members', async () => {
        await new Promise((r) => setTimeout(r, 60))
        return HttpResponse.json(MEMBERS as never)
      }),
      http.get('*/api/v1/projects/prj_ops/members', () =>
        HttpResponse.json({
          items: [
            {
              id: 'mem_ops',
              person: { id: 'usr_ops', kind: 'person', display_name: 'Ops person' },
              role: 'viewer',
            },
          ],
          next_cursor: null,
        }),
      ),
    )
    const w = mount(SettingsMembers, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await w.setProps({ projectId: 'prj_ops', projectName: 'Ops' })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    const names = w.findAll('[data-testid="member-row"]').map((r) => r.text())
    expect(names.some((t) => t.includes('Ops person'))).toBe(true)
    expect(names.some((t) => t.includes('Dana'))).toBe(false)
  })
})
