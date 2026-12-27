import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import FactoryView from './FactoryView.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2103 RED: the new-agent modal (v14 §8.1; FR-X-018). Description slug,
// type cards, the run cards with their four control lines, packs, source and
// model pills, and the create ladder: POST then PATCH the new draft.

const server = useMswServer()

type Agent = components['schemas']['Agent']

const createdAgent = (name: string, template: string): Agent =>
  ({
    id: `def_${name}`,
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
]

const harnesses = [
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
]

const sources = [
  {
    id: 'src_anthropic',
    kind: 'api_key',
    models: ['claude-sonnet-4', 'claude-haiku-4'],
    projects: [{ id: 'prj_billing', name: 'Billing' }],
    spend_30d: { amount: 12.5, currency: 'USD' },
    set_by: 'usr_ann',
    set_at: '2026-12-01T10:00:00Z',
  },
  {
    id: 'src_openai',
    kind: 'coding_plan',
    models: ['gpt-5', 'gpt-5-mini'],
    projects: [{ id: 'prj_billing', name: 'Billing' }],
    spend_30d: { amount: 4, currency: 'USD' },
    set_by: 'usr_ann',
    set_at: '2026-12-01T10:00:00Z',
  },
]

const configOk = () =>
  HttpResponse.json({
    agent: 'def_reviewer',
    fields: [
      { name: 'job', value: 'Review changes', source: 'project' },
      { name: 'harness', value: 'kroker', source: 'project' },
      { name: 'source', value: 'src_anthropic', source: 'project' },
      { name: 'model', value: 'claude-sonnet-4', source: 'project' },
    ],
    rules: [],
    what_will_run: [],
  })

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

function mockReads() {
  server.use(
    http.get('*/api/v1/agents', () => HttpResponse.json({ items: AGENTS, next_cursor: null })),
    http.get('*/api/v1/agents/:id/config', () => configOk()),
    http.get('*/api/v1/agents/:id/draft', () =>
      HttpResponse.json({
        base_version: 'av_2',
        scope: 'project',
        changes: [],
        etag: '"ad-1"',
      }),
    ),
    http.get('*/api/v1/agents/:id/versions', () =>
      HttpResponse.json({ items: [], next_cursor: null }),
    ),
    http.get('*/api/v1/harnesses', () =>
      HttpResponse.json({ items: harnesses, next_cursor: null }),
    ),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({ items: sources, page: { next_cursor: null } }),
    ),
  )
}

async function mountAt() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/factory', component: FactoryView },
      { path: '/graphs', component: { template: '<div />' } },
      { path: '/graphs/:sha', component: { template: '<div />' } },
      { path: '/compare', component: { template: '<div />' } },
      { path: '/interfaces', component: { template: '<div />' } },
    ],
  })
  void router.push('/factory?tab=agents')
  await router.isReady()
  const w = mount(FactoryView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('NewAgentModal (T2103)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the modal reads its title, subtitle, type cards and the slug from the description', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    await w.get('[data-testid="new-agent-btn"]').trigger('click')
    await flushPromises()

    const modal = w.get('[data-testid="new-agent-modal"]')
    expect(modal.text()).toContain('New agent')
    expect(modal.text()).toContain(
      'starts in shadow: it watches runs but decides nothing until you make it live',
    )
    expect(w.get('[data-testid="new-agent-tpl-check"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="new-agent-tpl-write"]').text()).toContain('Write')
    expect(w.get('[data-testid="new-agent-tpl-code"]').text()).toContain('Change code')

    await w
      .get('[data-testid="new-agent-desc"]')
      .setValue('Check every change for security problems!')
    await flushPromises()
    expect((w.get('[data-testid="new-agent-name"]').element as HTMLInputElement).value).toBe(
      'check-every',
    )
    await w.get('[data-testid="new-agent-name"]').setValue('my_own')
    await flushPromises()
    expect((w.get('[data-testid="new-agent-name"]').element as HTMLInputElement).value).toBe(
      'my_own',
    )
  })

  it('the run cards map installed harnesses by name; the registry stays out; sdk is planned', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    await w.get('[data-testid="new-agent-btn"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-testid="new-agent-run-kroker"]').exists()).toBe(true)
    expect(w.get('[data-testid="new-agent-run-claude_code"]').text()).toContain('Claude Code')
    expect(w.get('[data-testid="new-agent-run-claude_code"]').text()).toContain('2.1.0')
    expect(w.get('[data-testid="new-agent-run-opencode"]').exists()).toBe(true)
    expect(w.find('[data-testid="new-agent-run-cursor"]').exists()).toBe(false)
    expect(w.find('[data-testid="new-agent-run-sdk"]').exists()).toBe(true)
    expect(w.find('[data-testid="new-agent-run-sdk"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="new-agent-cap-claude_code-limits_access"]').text()).toContain('✓')
    expect(w.get('[data-testid="new-agent-cap-claude_code-asks_a_person"]').text()).toContain('✕')
    expect(w.get('[data-testid="new-agent-cap-claude_code-session_visible"]').text()).toContain('✓')
    expect(w.get('[data-testid="new-agent-cap-claude_code-counts_cost"]').text()).toContain('✓')
    expect(w.get('[data-testid="new-agent-cap-opencode-limits_access"]').text()).toContain('✕')

    expect(w.get('[data-testid="new-agent-run-kroker"]').attributes('aria-pressed')).toBe('true')
    await w.get('[data-testid="new-agent-tpl-code"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-agent-run-kroker"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="new-agent-run-claude_code"]').attributes('aria-pressed')).toBe(
      'true',
    )
    await w.get('[data-testid="new-agent-tpl-check"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-agent-run-kroker"]').attributes('aria-pressed')).toBe('true')
  })

  it('pack, source and model pills carry their defaults', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    await w.get('[data-testid="new-agent-btn"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-agent-pack-Careful judge"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(w.get('[data-testid="new-agent-source-src_anthropic"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(
      w.get('[data-testid="new-agent-model-claude-sonnet-4"]').attributes('aria-pressed'),
    ).toBe('true')
    expect(w.get('[data-testid="new-agent-model-claude-haiku-4"]').attributes('aria-pressed')).toBe(
      'false',
    )
    expect(w.text()).toContain('Saved as agents/')
    expect(w.get('[data-testid="new-agent-cancel"]').exists()).toBe(true)
  })

  it('create refuses a bad name without posting; a good one posts then patches the draft', async () => {
    await signIn()
    mockReads()
    const posts: Array<{ key: string | null; body: unknown }> = []
    const patches: Array<{ ifMatch: string | null; scope: string | null; body: unknown }> = []
    let listReads = 0
    server.use(
      http.get('*/api/v1/agents', () => {
        listReads += 1
        const made = posts.length ? [createdAgent('security-scan', 'reviewer')] : []
        return HttpResponse.json({ items: [...AGENTS, ...made], next_cursor: null })
      }),
      http.post('*/api/v1/agents', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(createdAgent('security-scan', 'reviewer'), { status: 201 })
      }),
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        patches.push({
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
    const { w } = await mountAt()
    await w.get('[data-testid="new-agent-btn"]').trigger('click')
    await flushPromises()

    await w.get('[data-testid="new-agent-desc"]').setValue('Scan changes')
    await w.get('[data-testid="new-agent-name"]').setValue('Bad Name!')
    await w.get('[data-testid="new-agent-create"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-agent-error"]').exists()).toBe(true)
    expect(w.get('[data-testid="new-agent-error"]').text().length).toBeGreaterThan(0)
    expect(posts).toHaveLength(0)

    await w.get('[data-testid="new-agent-name"]').setValue('security-scan')
    await w.get('[data-testid="new-agent-create"]').trigger('click')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({ name: 'security-scan', template: 'reviewer' })
    expect(patches).toHaveLength(1)
    expect(patches[0].ifMatch).toBe('"an-1"')
    expect(patches[0].scope).toBe('project')
    const changes = (patches[0].body as { changes: Array<{ field: string }> }).changes.map(
      (c) => c.field,
    )
    expect(changes).toContain('job')
    expect(changes).toContain('harness')
    expect(changes).toContain('source')
    expect(changes).toContain('model')
    expect(changes).toContain('thinking')
    expect(changes).toContain('permissions')
    expect(w.find('[data-testid="new-agent-modal"]').exists()).toBe(false)
    expect(listReads).toBeGreaterThan(1)
    expect(w.get('[data-testid="agent-item-def_security-scan"]').attributes('aria-pressed')).toBe(
      'true',
    )
  })

  it('the create button waits for a description; a refusal reads the detail', async () => {
    await signIn()
    mockReads()
    const posts: Array<unknown> = []
    server.use(
      http.post('*/api/v1/agents', () => {
        posts.push(1)
        return HttpResponse.json(
          { detail: 'that name is taken', title: 'conflict' },
          { status: 422 },
        )
      }),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="new-agent-btn"]').trigger('click')
    await flushPromises()

    await w.get('[data-testid="new-agent-create"]').trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(0)

    await w.get('[data-testid="new-agent-desc"]').setValue('Scan the diffs')
    await flushPromises()
    expect(w.get('[data-testid="new-agent-create"]').attributes('disabled')).toBeUndefined()

    server.use(
      http.post('*/api/v1/agents', () =>
        HttpResponse.json({ detail: 'that name is taken', title: 'conflict' }, { status: 422 }),
      ),
    )
    await w.get('[data-testid="new-agent-create"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-agent-error"]').text()).toContain('that name is taken')
  })

  it('a failed patch after create still selects the agent and toasts the detail', async () => {
    await signIn()
    mockReads()
    let made = false
    server.use(
      http.get('*/api/v1/agents', () =>
        HttpResponse.json({
          items: made ? [...AGENTS, createdAgent('security-scan', 'reviewer')] : AGENTS,
          next_cursor: null,
        }),
      ),
      http.post('*/api/v1/agents', () => {
        made = true
        return HttpResponse.json(createdAgent('security-scan', 'reviewer'), { status: 201 })
      }),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({ detail: 'the gateway refused the draft', title: 'x' }, { status: 500 }),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="new-agent-btn"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="new-agent-desc"]').setValue('Scan the diffs')
    await w.get('[data-testid="new-agent-create"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toContain('the gateway refused the draft')
    expect(w.get('[data-testid="agent-item-def_security-scan"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(w.find('[data-testid="new-agent-modal"]').exists()).toBe(false)
  })
})
