import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import FactoryView from './FactoryView.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2103 RED: the field rows (v14 §8.3; AS-FAC-09/12). Controls, sources,
// draft overrides with reset, the PATCH ladder with its refusals, the notes,
// the off rows and the versions info. The list, header and modal live in
// FactoryAgentsTab.test.ts and NewAgentModal.test.ts.

const server = useMswServer()

type Agent = components['schemas']['Agent']
type AgentConfig = components['schemas']['AgentConfig']

const field = (
  name: string,
  value: unknown,
  source: AgentConfig['fields'][number]['source'] = 'project',
  reset?: string,
) => ({ name, value, source, ...(reset ? { reset } : {}) })

const agent = (over: Partial<Agent> & { id: string; name: string; template: string }): Agent =>
  ({
    scope: 'instance',
    runtime: 'builtin',
    saved_by: 'usr_ann',
    saved_at: '2026-12-01T10:00:00Z',
    live: { version: 'av_2', moved_at: '2026-12-10T10:00:00Z' },
    draft: null,
    ...over,
  }) as Agent

const AGENTS: Agent[] = [
  agent({ id: 'def_reviewer', name: 'Reviewer', template: 'reviewer' }),
  agent({ id: 'def_qa', name: 'QA', template: 'qa' }),
]

const configFor = (
  agentId: string,
  fields: AgentConfig['fields'] = [],
  over: Partial<AgentConfig> = {},
): AgentConfig => {
  const defaults: AgentConfig['fields'] = [
    field('job', 'Review changes for security problems'),
    field('harness', 'kroker'),
    field('source', 'src_anthropic'),
    field('model', 'claude-sonnet-4'),
    field('budget', 2),
    field('files', 'read'),
    field('integrations', ['GitHub', 'Sentry']),
    field('recall', ['gotcha', 'research_leads']),
    field('thinking', 'high'),
    field('prompt', `${'word '.repeat(132).trim()}`, 'agent', 'Back to the role file'),
    field('banks', 'project only'),
    field('shell', 'allowlist'),
    field('validation_retries', 2),
    field('eval_cases', 3),
    field('where', 'kroker'),
    field('timeout', '30m'),
    field('mode', 'live'),
  ]
  const merged = [...defaults]
  for (const f of fields) {
    const at = merged.findIndex((x) => x.name === f.name)
    if (f.value === undefined) {
      if (at >= 0) merged.splice(at, 1)
    } else if (at >= 0) merged[at] = f
    else merged.push(f)
  }
  return { agent: agentId, fields: merged, rules: [], what_will_run: [], ...over } as AgentConfig
}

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
  {
    id: 'src_lab_only',
    kind: 'api_key',
    models: ['llama-4'],
    projects: [{ id: 'prj_atlas', name: 'Atlas' }],
    spend_30d: { amount: 0, currency: 'USD' },
    set_by: 'usr_ann',
    set_at: '2026-12-01T10:00:00Z',
  },
]

async function signIn(kind: 'person' | 'agent_session' = 'person') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal:
          kind === 'agent_session'
            ? { id: 'ses_agent', kind: 'agent_session', display_name: 'agent' }
            : { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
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

function mockReads(
  opts: {
    draftChanges?: Array<{ field: string; value: unknown }>
    fields?: AgentConfig['fields']
    configOver?: Partial<AgentConfig>
    runtime?: 'builtin' | 'harness'
  } = {},
) {
  const listAgent = agent({
    id: 'def_reviewer',
    name: 'Reviewer',
    template: 'reviewer',
    runtime: opts.runtime ?? 'builtin',
  })
  server.use(
    http.get('*/api/v1/agents', () =>
      HttpResponse.json({ items: [listAgent, AGENTS[1]], next_cursor: null }),
    ),
    http.get('*/api/v1/agents/:id/config', ({ request }) => {
      const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0] ?? ''
      return HttpResponse.json(configFor(id, opts.fields ?? [], opts.configOver))
    }),
    http.get('*/api/v1/agents/:id/draft', () =>
      HttpResponse.json({
        base_version: 'av_2',
        scope: 'project',
        changes: opts.draftChanges ?? [],
        etag: '"ad-1"',
      }),
    ),
    http.get('*/api/v1/agents/:id/versions', () =>
      HttpResponse.json({
        items: [
          {
            id: 'av_2',
            saved_by: 'usr_ann',
            saved_at: '2026-12-10T10:00:00Z',
            changed: 'tightened the checklist',
            live: true,
          },
          { id: 'av_1', saved_by: 'usr_raj', saved_at: '2026-11-01T09:00:00Z', live: false },
        ],
        next_cursor: null,
      }),
    ),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({ items: sources, page: { next_cursor: null } }),
    ),
  )
}

async function mountAt(path = '/factory?tab=agents') {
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
  void router.push(path)
  await router.isReady()
  const w = mount(FactoryView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

async function open(w: Awaited<ReturnType<typeof mountAt>>['w'], section: string) {
  await w.get(`[data-testid="agent-sec-${section}"]`).trigger('click')
  await flushPromises()
}

describe('AgentFields (T2103)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('rows read label, hint, control and source; unserved fields read not set', async () => {
    await signIn()
    mockReads({ fields: [field('thinking', undefined)] })
    const { w } = await mountAt()
    const row = w.get('[data-testid="agent-row-job"]')
    expect(row.text()).toContain('Job')
    expect(row.find('[data-testid="agent-input-job"]').exists()).toBe(true)
    expect(row.text().length).toBeGreaterThan('Job'.length)
    expect(w.get('[data-testid="agent-src-job"]').text()).toBe('project')
    expect(w.get('[data-testid="agent-opt-budget-2"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="agent-opt-budget-5"]').attributes('aria-pressed')).toBe('false')
    await open(w, 'model')
    expect(w.find('[data-testid="agent-opt-thinking-high"]').exists()).toBe(true)
    expect(w.get('[data-testid="agent-opt-thinking-high"]').attributes('aria-pressed')).toBe(
      'false',
    )
    expect(w.get('[data-testid="agent-src-thinking"]').text()).toBe('not set')
    await open(w, 'instructions')
    expect(w.get('[data-testid="agent-src-prompt"]').text()).toBe('agent')
    expect(w.get('[data-testid="agent-reset-prompt"]').exists()).toBe(true)
  })

  it('a served value matching no option shows as an extra selected pill', async () => {
    await signIn()
    mockReads({ fields: [field('web', 'full')] })
    const { w } = await mountAt()
    await open(w, 'tools')
    expect(w.get('[data-testid="agent-row-web"]').text()).toContain('full')
    expect(w.get('[data-testid="agent-src-web"]').text()).toBe('project')
  })

  it('toggles read aria-checked; chips carry the served array', async () => {
    await signIn()
    mockReads({ fields: [field('conversation_search', true), field('reminders', false)] })
    const { w } = await mountAt()
    await open(w, 'memory')
    expect(
      w.get('[data-testid="agent-switch-conversation_search"]').attributes('aria-checked'),
    ).toBe('true')
    await open(w, 'instructions')
    expect(w.get('[data-testid="agent-switch-reminders"]').attributes('aria-checked')).toBe('false')
    await open(w, 'essentials')
    expect(w.get('[data-testid="agent-opt-recall-gotcha"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="agent-opt-recall-gate_feedback"]').attributes('aria-pressed')).toBe(
      'false',
    )
  })

  it('a draft change overrides the served value with the edited source and a reset', async () => {
    await signIn()
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-opt-model-gpt-5"]').attributes('aria-pressed')).toBe('true')
    expect(
      w.get('[data-testid="agent-opt-model-claude-sonnet-4"]').attributes('aria-pressed'),
    ).toBe('false')
    expect(w.get('[data-testid="agent-src-model"]').text()).toBe('edited')
    expect(w.get('[data-testid="agent-reset-model"]').exists()).toBe(true)
  })

  it('edits patch the draft: seg, text, toggle, chips, pack and source+model', async () => {
    await signIn()
    mockReads()
    const patches: Array<{ ifMatch: string | null; scope: string | null; body: unknown }> = []
    server.use(
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        patches.push({
          ifMatch: request.headers.get('If-Match'),
          scope: new URL(request.url).searchParams.get('scope'),
          body: await request.json(),
        })
        return HttpResponse.json({
          base_version: 'av_2',
          scope: 'project',
          changes: [{ field: 'budget', value: 5 }],
          etag: '"ad-2"',
        })
      }),
    )
    const { w } = await mountAt()

    await w.get('[data-testid="agent-opt-budget-5"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)).toMatchObject({ ifMatch: '"ad-1"', scope: 'project' })
    expect(patches.at(-1)?.body).toEqual({ changes: [{ field: 'budget', value: 5 }] })

    await w.get('[data-testid="agent-input-job"]').setValue('Watch the diffs')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({ changes: [{ field: 'job', value: 'Watch the diffs' }] })

    await open(w, 'instructions')
    await w.get('[data-testid="agent-switch-reminders"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({ changes: [{ field: 'reminders', value: true }] })
    await open(w, 'essentials')

    await w.get('[data-testid="agent-opt-recall-gate_feedback"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({
      changes: [{ field: 'recall', value: ['gotcha', 'research_leads', 'gate_feedback'] }],
    })

    await w.get('[data-testid="agent-opt-pack-Careful judge"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({
      changes: [
        { field: 'thinking', value: 'high' },
        { field: 'self_review', value: true },
        { field: 'permissions', value: 'read-only' },
        { field: 'files', value: 'read' },
        { field: 'loops', value: 'stop' },
      ],
    })

    await w.get('[data-testid="agent-opt-source-src_openai"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({
      changes: [
        { field: 'source', value: 'src_openai' },
        { field: 'model', value: 'gpt-5' },
      ],
    })
  })

  it('reset sends a null value; a served edited field with a reset string offers it too', async () => {
    await signIn()
    mockReads({
      draftChanges: [{ field: 'model', value: 'gpt-5' }],
      fields: [field('job', 'Edited job', 'edited', 'Back to the company default')],
    })
    const patches: Array<{ body: unknown }> = []
    server.use(
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        patches.push({ body: await request.json() })
        return HttpResponse.json({
          base_version: 'av_2',
          scope: 'project',
          changes: [],
          etag: '"ad-2"',
        })
      }),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="agent-reset-model"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({ changes: [{ field: 'model', value: null }] })
    await w.get('[data-testid="agent-reset-job"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({ changes: [{ field: 'job', value: null }] })
  })

  it('a refused patch reads the detail, 412 re-reads, rejection reads the fallback', async () => {
    await signIn()
    mockReads()
    let drafts = 0
    server.use(
      http.get('*/api/v1/agents/:id/draft', () => {
        drafts += 1
        return HttpResponse.json({
          base_version: 'av_2',
          scope: 'project',
          changes: [],
          etag: '"ad-1"',
        })
      }),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json(
          { detail: 'a judge on the same weights as dev is refused (ADR-6)', title: 'validation' },
          { status: 422 },
        ),
      ),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="agent-opt-model-claude-haiku-4"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-error-model"]').text()).toContain(
      'a judge on the same weights as dev is refused (ADR-6)',
    )

    server.use(
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({ detail: 'stale', title: 'stale_if_match' }, { status: 412 }),
      ),
    )
    const gets = drafts
    await w.get('[data-testid="agent-opt-model-claude-haiku-4"]').trigger('click')
    await flushPromises()
    expect(drafts).toBeGreaterThan(gets)

    server.use(http.patch('*/api/v1/agents/:id/draft', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="agent-opt-model-claude-haiku-4"]').trigger('click')
    await flushPromises()
    expect(rejected.get('[data-testid="agent-error-model"]').text()).toBe(
      'Could not update agent draft',
    )
  })

  it('the notes: same-family model, thin prompt, no eval cases and the access verdicts', async () => {
    await signIn()
    mockReads({
      fields: [field('prompt', 'too short'), field('eval_cases', 0)],
      configOver: { what_will_run: ['same_family_as_dev'] },
    })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-note-model"]').text()).toBe(
      'Same family as dev: a judge on the same weights tends to agree with it (ADR-6).',
    )
    await open(w, 'instructions')
    expect(w.get('[data-testid="agent-note-prompt"]').text()).toBe(
      'Short prompts underperform: add the process, a checklist and an example.',
    )
    await open(w, 'evaluation')
    expect(w.get('[data-testid="agent-note-eval_cases"]').text()).toBe(
      'No eval cases: changes to this agent are not checked. Add cases from past runs.',
    )

    mockReads({
      fields: [field('harness', 'opencode')],
      runtime: 'harness',
      configOver: {
        rules: [
          {
            rule: 'escalate',
            verdicts: { opencode: 'deny', cursor: 'deny', kroker: 'allow' },
          },
        ],
      },
    })
    const { w: harness } = await mountAt()
    await open(harness, 'safety')
    const access = harness.get('[data-testid="agent-row-access_rules"]').text()
    expect(access).toContain('opencode · escalate → deny')
    expect(access).toContain('cursor · escalate → deny')
    expect(access).toContain('kroker · escalate → allow')
    expect(access).toContain('OpenCode enforces native rules only; escalate becomes deny.')
  })

  it('off rows read their reason with no control and no source', async () => {
    await signIn()
    mockReads({
      fields: [field('harness', 'opencode')],
      runtime: 'harness',
    })
    const { w } = await mountAt()
    await open(w, 'model')
    expect(w.get('[data-testid="agent-off-thinking"]').text()).toBe(
      'Not set here · OpenCode runs its own loop',
    )
    expect(w.find('[data-testid="agent-opt-thinking-high"]').exists()).toBe(false)
    expect(w.find('[data-testid="agent-src-thinking"]').exists()).toBe(false)
    await open(w, 'output')
    expect(w.get('[data-testid="agent-off-validation_retries"]').text()).toBe(
      'Not set here · Harness output is not schema-validated',
    )
    expect(w.find('[data-testid="agent-switch-must_pass_tests"]').exists()).toBe(false)
    expect(w.get('[data-testid="agent-off-must_pass_tests"]').exists()).toBe(true)
  })

  it('must_pass_tests reads off under Kroker unless Change code; the versions info lists history', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    await open(w, 'output')
    expect(w.get('[data-testid="agent-off-must_pass_tests"]').text()).toBe(
      'Not set here · Only for Change code',
    )
    await w.get('[data-testid="agent-sec-evaluation"]').trigger('click')
    await flushPromises()
    const evalInfo = w.get('[data-testid="agent-row-versions"]').text()
    expect(evalInfo).toContain('tightened the checklist · 2026-12-10 · live')
    expect(evalInfo).toContain('av_1 · 2026-11-01')
    expect(w.get('[data-testid="agent-row-eval_cases"]').text()).toContain('3 cases')
  })

  it('source options follow the models read; project scope filters to the project', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.find('[data-testid="agent-opt-source-src_lab_only"]').exists()).toBe(false)
    expect(w.get('[data-testid="agent-opt-source-src_openai"]').exists()).toBe(true)
    await w.get('[data-testid="scope-instance"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-opt-source-src_lab_only"]').exists()).toBe(true)
  })

  it('a non-judge gets disabled controls and no resets', async () => {
    await signIn('agent_session')
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-opt-budget-5"]').attributes('disabled')).toBeDefined()
    await open(w, 'instructions')
    expect(w.get('[data-testid="agent-switch-reminders"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="agent-reset-prompt"]').exists()).toBe(false)
  })

  it('budget none travels as a word, since a null value resets; no source says so', async () => {
    await signIn()
    mockReads({ fields: [field('source', undefined)] })
    const patches: unknown[] = []
    server.use(
      http.patch('*/api/v1/agents/:id/draft', async ({ request }) => {
        patches.push(await request.json())
        return HttpResponse.json({
          base_version: 'av_2',
          scope: 'project',
          changes: [{ field: 'budget', value: 'none' }],
          etag: '"ad-2"',
        })
      }),
      http.get('*/api/v1/models', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
    )
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-row-source"]').text()).toContain('No source connected')

    await w.get('[data-testid="agent-opt-budget-null"]').trigger('click')
    await flushPromises()
    expect(patches).toEqual([{ changes: [{ field: 'budget', value: 'none' }] }])
    expect(w.get('[data-testid="agent-opt-budget-null"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="agent-yaml"]').text()).toContain('budget_usd: null')
  })
})
