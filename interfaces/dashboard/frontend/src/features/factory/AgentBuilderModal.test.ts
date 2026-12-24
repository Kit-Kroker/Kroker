import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import AgentBuilderModal from './AgentBuilderModal.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2105 RED: the builder overlay chrome and the saving ladder (v14 §10;
// FR-BLD-001..005, FR-FAC-033). Full-screen dialog, the three modes' titles
// and primaries, fresh state per open, and save: validate, POST the agent,
// PATCH its draft, later saves patch only, refusals keep the agent. The
// chat and the configure panel have their own files.

const server = useMswServer()

type Agent = components['schemas']['Agent']

const createdAgent = (name: string, template: string): Agent =>
  ({
    id: `agt_${name}`,
    name,
    scope: 'project',
    template,
    runtime: 'builtin',
    saved_by: 'usr_dana',
    saved_at: '2026-12-24T10:00:00Z',
    live: null,
    draft: { base_version: 'av_0', etag: '"an-1"' },
  }) as Agent

const AGENTS: Agent[] = [
  {
    id: 'def_reviewer',
    name: 'Reviewer',
    scope: 'instance',
    template: 'reviewer',
    runtime: 'builtin',
    saved_by: 'usr_ann',
    saved_at: '2026-12-01T10:00:00Z',
    live: { version: 'av_2', moved_at: '2026-12-10T10:00:00Z' },
    draft: null,
  } as Agent,
  {
    id: 'def_dev',
    name: 'Dev',
    scope: 'instance',
    template: 'dev',
    runtime: 'harness',
    saved_by: 'usr_max',
    saved_at: '2026-12-01T10:00:00Z',
    live: { version: 'av_1', moved_at: '2026-12-10T10:00:00Z' },
    draft: null,
  } as Agent,
]

async function signIn() {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          {
            project: { id: 'prj_billing', name: 'Billing' },
            description: 'Billing',
            role: 'tech_lead',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = 'prj_billing'
  return auth
}

function mockReads(opts: { failAll?: boolean } = {}) {
  server.use(
    http.get('*/api/v1/agents', () =>
      opts.failAll ? HttpResponse.error() : HttpResponse.json({ items: AGENTS, next_cursor: null }),
    ),
    http.get('*/api/v1/agents/:id/config', () =>
      opts.failAll
        ? HttpResponse.error()
        : HttpResponse.json({
            agent: 'def_dev',
            fields: [{ name: 'model', value: 'glm-5.3', source: 'project' }],
            rules: [],
            what_will_run: [],
          }),
    ),
    http.get('*/api/v1/harnesses', () =>
      opts.failAll
        ? HttpResponse.error()
        : HttpResponse.json({
            items: [
              {
                id: 'hrn_claude',
                name: 'Claude Code',
                detail: { version: '2.1.0', pinned: true, rule_layers: ['native'] },
                limits_access: true,
                asks_a_person: false,
                session_visible: true,
                counts_cost: true,
                status: 'installed',
                used_by: [],
                benchmark: { adapter: true, verified_case: true },
              },
              {
                id: 'hrn_opencode',
                name: 'OpenCode',
                detail: { version: '0.6.0', pinned: false, rule_layers: ['native'] },
                limits_access: false,
                asks_a_person: false,
                session_visible: false,
                counts_cost: true,
                status: 'installed',
                used_by: [],
                benchmark: { adapter: true, verified_case: true },
              },
              {
                id: 'hrn_codex',
                name: 'Codex CLI',
                detail: { version: '1.0.0', pinned: false, rule_layers: [] },
                limits_access: true,
                asks_a_person: true,
                session_visible: true,
                counts_cost: true,
                status: 'registry',
                used_by: [],
                benchmark: { adapter: false, verified_case: false },
              },
            ],
            next_cursor: null,
          }),
    ),
    http.get('*/api/v1/models', () =>
      opts.failAll
        ? HttpResponse.error()
        : HttpResponse.json({
            items: [
              {
                id: 'src_zai',
                kind: 'coding_plan',
                models: ['glm-5.3', 'glm-5.2'],
                projects: [{ id: 'prj_billing', name: 'Billing' }],
                spend_30d: { amount: 3, currency: 'USD' },
                set_by: 'usr_ann',
                set_at: '2026-12-01T10:00:00Z',
              },
              {
                id: 'src_anthropic',
                kind: 'api_key',
                models: ['claude-sonnet-4-6', 'claude-opus-5'],
                projects: [{ id: 'prj_billing', name: 'Billing' }],
                spend_30d: { amount: 12, currency: 'USD' },
                set_by: 'usr_ann',
                set_at: '2026-12-01T10:00:00Z',
              },
            ],
            page: { next_cursor: null },
          }),
    ),
  )
}

type ModalProps = {
  mode?: 'step' | 'agent' | 'automation'
  stage?: 'understand' | 'design' | 'build' | 'ship'
  after?: string
}

async function mountModal(props: ModalProps = {}) {
  const w = mount(AgentBuilderModal, {
    attachTo: document.body,
    props: {
      open: true,
      mode: 'agent',
      projectId: 'prj_billing',
      ...props,
    },
  })
  await flushPromises()
  return w
}

/** Describe an agent in the chat so the draft exists. */
async function draftViaChat(
  w: ReturnType<typeof mount>,
  text = 'Check every change for security problems',
) {
  await w.get('[data-testid="builder-input"]').setValue(text)
  await w.get('[data-testid="builder-send"]').trigger('click')
  await flushPromises()
}

describe('AgentBuilderModal (T2105)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the overlay reads the mode titles, the note and the primaries; draft gates the primary', async () => {
    await signIn()
    mockReads()
    const step = await mountModal({ mode: 'step', stage: 'build', after: 'Code' })
    expect(step.get('[data-testid="agent-builder-modal"]').attributes('role')).toBe('dialog')
    expect(step.get('[data-testid="agent-builder-modal"]').attributes('aria-modal')).toBe('true')
    expect(step.get('[data-testid="agent-builder-modal"]').attributes('aria-label')).toBe(
      'Agent builder',
    )
    expect(step.get('[data-testid="builder-title"]').text()).toBe('New step · Build, after Code')
    expect(step.get('[data-testid="builder-primary"]').text()).toBe('Add as shadow step')

    const agent = await mountModal({ mode: 'agent' })
    expect(agent.get('[data-testid="builder-title"]').text()).toBe('New agent')
    expect(agent.get('[data-testid="builder-primary"]').text()).toBe('Create agent')
    expect(agent.get('[data-testid="builder-note"]').text()).toBe(
      'Starts in shadow · saved as agents/<name>/',
    )
    expect(agent.get('[data-testid="builder-primary"]').attributes('disabled')).toBeDefined()

    await draftViaChat(agent)
    expect(agent.get('[data-testid="builder-primary"]').attributes('disabled')).toBeUndefined()

    const automation = await mountModal({ mode: 'automation' })
    expect(automation.get('[data-testid="builder-title"]').text()).toBe('New automation')
    expect(automation.get('[data-testid="builder-primary"]').text()).toBe('Create automation')

    const noAfter = await mountModal({ mode: 'step', stage: 'build' })
    expect(noAfter.get('[data-testid="builder-title"]').text()).toBe('New step · Build')
  })

  it('Escape and the back button close; focus moves inside; each open starts fresh', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    expect(
      (document.activeElement as HTMLElement | null)?.closest?.(
        '[data-testid="agent-builder-modal"]',
      ),
    ).not.toBeNull()

    await draftViaChat(w)
    expect(w.find('[data-testid="builder-name"]').exists()).toBe(true)
    await w.get('[data-testid="builder-back"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)

    await w.setProps({ open: false })
    await flushPromises()
    await w.setProps({ open: true })
    await flushPromises()
    expect(w.find('[data-testid="builder-name"]').exists()).toBe(false)

    await w.get('[data-testid="builder-input"]').setValue('Check the changes')
    await w.get('[data-testid="builder-input"]').trigger('keydown', { key: 'Escape' })
    await flushPromises()
    expect(w.emitted('close')?.length).toBe(2)
  })

  it('no /builder/sessions endpoint is called, and failing reads degrade quietly', async () => {
    await signIn()
    const builderSessions: string[] = []
    server.use(
      http.post('*/api/v1/builder/sessions', () => {
        builderSessions.push('hit')
        return HttpResponse.json({})
      }),
    )
    mockReads({ failAll: true })
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w, 'Check the changes')
    expect(w.find('[data-testid="builder-name"]').exists()).toBe(true)
    expect(builderSessions).toEqual([])
  })

  it('saving posts the agent then patches its draft and emits created', async () => {
    await signIn()
    mockReads()
    const posts: Array<{ key: string | null; body: unknown }> = []
    const patches: Array<{
      id: string
      ifMatch: string | null
      scope: string | null
      body: unknown
    }> = []
    server.use(
      http.post('*/api/v1/agents', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(createdAgent('security-check', 'reviewer'), { status: 201 })
      }),
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0] ?? ''
        patches.push({
          id,
          ifMatch: request.headers.get('If-Match'),
          scope: new URL(request.url).searchParams.get('scope'),
          body: await request.json(),
        })
        return HttpResponse.json({
          base_version: 'av_0',
          scope: 'project',
          changes: [],
          etag: '"an-2"',
        })
      }),
    )
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w)
    await w.get('[data-testid="builder-name"]').setValue('security-check')
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({ name: 'security-check', template: 'reviewer' })
    expect(patches).toHaveLength(1)
    expect(patches[0].id).toBe('agt_security-check')
    expect(patches[0].ifMatch).toBe('"an-1"')
    expect(patches[0].scope).toBe('project')
    const fields = (patches[0].body as { changes: Array<{ field: string }> }).changes.map(
      (c) => c.field,
    )
    expect(fields).toContain('job')
    expect(fields).toContain('type')
    expect(fields).toContain('prompt')
    expect(fields).toContain('on_problem')
    const emitted = w.emitted('created')?.[0]?.[0] as { agentId: string; name: string }
    expect(emitted).toEqual({ agentId: 'agt_security-check', name: 'security-check' })
    expect(w.emitted('close')).toHaveLength(1)
  })

  it('a name outside the shape is refused locally and nothing is sent', async () => {
    await signIn()
    mockReads()
    const posts: Array<unknown> = []
    server.use(
      http.post('*/api/v1/agents', () => {
        posts.push(1)
        return HttpResponse.json(createdAgent('x', 'reviewer'), { status: 201 })
      }),
    )
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w)
    await w.get('[data-testid="builder-name"]').setValue('Bad Name!')
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-error"]').exists()).toBe(true)
    expect(posts).toHaveLength(0)
    expect(w.emitted('created')).toBeUndefined()
  })

  it('a refused post shows the detail and re-enables; the retry still posts once', async () => {
    await signIn()
    mockReads()
    let posts = 0
    server.use(
      http.post('*/api/v1/agents', async () => {
        posts += 1
        return HttpResponse.json(
          { detail: 'that name is taken', title: 'conflict' },
          { status: 422 },
        )
      }),
    )
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w)
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-error"]').text()).toContain('that name is taken')
    expect(w.get('[data-testid="builder-primary"]').attributes('disabled')).toBeUndefined()

    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(posts).toBe(2)
  })

  it('a refused patch after a create keeps the agent; the retry patches without a second post', async () => {
    await signIn()
    mockReads()
    let posts = 0
    const patches: Array<{ ifMatch: string | null }> = []
    server.use(
      http.post('*/api/v1/agents', () => {
        posts += 1
        return HttpResponse.json(createdAgent('security-check', 'reviewer'), { status: 201 })
      }),
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        patches.push({ ifMatch: request.headers.get('If-Match') })
        if (patches.length === 1) {
          return HttpResponse.json(
            { detail: 'the gateway refused the draft', title: 'x' },
            { status: 500 },
          )
        }
        return HttpResponse.json({
          base_version: 'av_0',
          scope: 'project',
          changes: [],
          etag: '"an-2"',
        })
      }),
    )
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w)
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-error"]').text()).toContain('the gateway refused the draft')
    expect(w.emitted('created')).toBeUndefined()

    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(posts).toBe(1)
    expect(patches).toHaveLength(2)
    expect(patches[1].ifMatch).toBe('"an-1"')
    expect(w.emitted('created')).toHaveLength(1)
  })

  it('after a save in this session, later saves patch only and the name turns read-only', async () => {
    await signIn()
    mockReads()
    let posts = 0
    const patches: Array<{ ifMatch: string | null }> = []
    const runs: Array<{ key: string | null }> = []
    server.use(
      http.post('*/api/v1/agents', () => {
        posts += 1
        return HttpResponse.json(createdAgent('security-check', 'reviewer'), { status: 201 })
      }),
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        patches.push({ ifMatch: request.headers.get('If-Match') })
        return HttpResponse.json({
          base_version: 'av_0',
          scope: 'project',
          changes: [],
          etag: patches.length === 1 ? '"an-2"' : '"an-3"',
        })
      }),
      http.post('*/api/v1/agents/:id/dry-run', ({ request }) => {
        runs.push({ key: request.headers.get('Idempotency-Key') })
        return HttpResponse.json({ runs: [] })
      }),
    )
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w)
    await w.get('[data-testid="builder-tab-test"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-test-run"]').text()).toBe(
      'Save agents/security-check/ and try on the last 5 runs',
    )
    await w.get('[data-testid="builder-test-run"]').trigger('click')
    await flushPromises()
    expect(posts).toBe(1)
    expect(patches).toHaveLength(1)
    expect(runs).toHaveLength(1)
    expect(runs[0].key).toBeTruthy()
    expect(w.get('[data-testid="builder-test-run"]').text()).toBe('Try on the last 5 runs')

    await w.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()
    expect((w.get('[data-testid="builder-name"]').element as HTMLInputElement).readOnly).toBe(true)
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(posts).toBe(1)
    expect(patches).toHaveLength(2)
    expect(patches[1].ifMatch).toBe('"an-2"')
    expect(w.emitted('created')).toHaveLength(1)
  })

  it('an automation saves the agent, then posts the automation with trigger, run-as and budget', async () => {
    await signIn()
    mockReads()
    const autos: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.post('*/api/v1/agents', () =>
        HttpResponse.json(createdAgent('security-check', 'reviewer'), { status: 201 }),
      ),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({
          base_version: 'av_0',
          scope: 'project',
          changes: [],
          etag: '"an-2"',
        }),
      ),
      http.post('*/api/v1/automations', async ({ request }) => {
        autos.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(
          {
            id: 'aut_1',
            name: 'security-check',
            trigger: { kind: 'tracker', tracker: 'github' },
            action: { kind: 'agent', agent: 'agt_security-check' },
            run_as: 'usr_dana',
            budget_owner: 'usr_dana',
            state: 'shadow',
          },
          { status: 201 },
        )
      }),
    )
    const w = await mountModal({ mode: 'automation' })
    await draftViaChat(w, 'Review new PRs for security problems')
    await w.get('[data-testid="builder-trigger-pr-opened"]').trigger('click')
    await w.get('[data-testid="builder-runas-me"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()

    expect(autos).toHaveLength(1)
    expect(autos[0].key).toBeTruthy()
    expect(autos[0].body).toEqual({
      name: 'security-check',
      trigger: { kind: 'tracker', tracker: 'github' },
      action: { kind: 'agent', agent: 'agt_security-check' },
      run_as: 'usr_dana',
      budget_owner: 'usr_dana',
    })
    expect(w.emitted('created')).toHaveLength(1)
    expect(w.emitted('close')).toHaveLength(1)
  })

  it('run as service budgets the team; no trigger keeps the primary disabled', async () => {
    await signIn()
    mockReads()
    const autos: Array<{ body: unknown }> = []
    server.use(
      http.post('*/api/v1/agents', () =>
        HttpResponse.json(createdAgent('night-watch', 'reviewer'), { status: 201 }),
      ),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({ base_version: 'av_0', scope: 'project', changes: [], etag: '"an-2"' }),
      ),
      http.post('*/api/v1/automations', async ({ request }) => {
        autos.push({ body: await request.json() })
        return HttpResponse.json(
          {
            id: 'aut_2',
            name: 'night-watch',
            trigger: { kind: 'schedule', schedule: '0 2 * * *' },
            action: { kind: 'agent', agent: 'agt_night-watch' },
            run_as: 'kroker',
            budget_owner: 'usr_dana',
            state: 'shadow',
          },
          { status: 201 },
        )
      }),
    )
    const w = await mountModal({ mode: 'automation' })
    await draftViaChat(w, 'Watch the sentry issues every night')
    await w.get('[data-testid="builder-trigger-every-night"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="builder-runas-service"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()
    expect(autos[0].body).toMatchObject({ run_as: 'kroker', budget_owner: 'usr_dana' })

    const fresh = await mountModal({ mode: 'automation' })
    await draftViaChat(fresh, 'Watch the sentry issues every night')
    expect(fresh.get('[data-testid="builder-primary"]').attributes('disabled')).toBeDefined()
    await fresh.get('[data-testid="builder-trigger-pr-opened"]').trigger('click')
    await flushPromises()
    expect(fresh.get('[data-testid="builder-primary"]').attributes('disabled')).toBeUndefined()
  })

  it('a double submit posts once', async () => {
    await signIn()
    mockReads()
    let posts = 0
    server.use(
      http.post('*/api/v1/agents', () => {
        posts += 1
        return HttpResponse.json(createdAgent('security-check', 'reviewer'), { status: 201 })
      }),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({ base_version: 'av_0', scope: 'project', changes: [], etag: '"an-2"' }),
      ),
    )
    const w = await mountModal({ mode: 'agent' })
    await draftViaChat(w)
    const primary = w.get('[data-testid="builder-primary"]')
    await primary.trigger('click')
    await primary.trigger('click')
    await flushPromises()
    expect(posts).toBe(1)
  })
})
