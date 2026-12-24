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

// T2103 RED: the agents list, header, draft bar and section tabs (v14 §8.1,
// §8.2; FR-X-018; AS-FAC-09/10). The rows read each agent's config, the
// header names the effective runtime, and the draft bar publishes. The
// fields and the modal live in AgentFields.test.ts and NewAgentModal.test.ts.

const server = useMswServer()

type Agent = components['schemas']['Agent']
type AgentConfig = components['schemas']['AgentConfig']

const PROMPT = Array.from({ length: 132 }, (_, i) => `word${i}`).join(' ')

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
  agent({ id: 'def_risk', name: 'Risk', template: 'risk' }),
  agent({ id: 'custom_scan', name: 'Security scan', template: 'reviewer' }),
  agent({ id: 'def_clarify', name: 'Clarify', template: 'clarify' }),
  agent({ id: 'def_architect', name: 'Architect', template: 'architect' }),
  agent({ id: 'def_planner', name: 'Planner', template: 'planner' }),
  agent({ id: 'def_dev', name: 'Dev', template: 'dev' }),
  agent({ id: 'def_test', name: 'Test', template: 'test' }),
]

const field = (
  name: string,
  value: unknown,
  source: AgentConfig['fields'][number]['source'] = 'project',
  reset?: string,
) => ({ name, value, source, ...(reset ? { reset } : {}) })

const configFor = (
  agentId: string,
  over: Partial<AgentConfig> = {},
  fields: AgentConfig['fields'] = [],
): AgentConfig => {
  const defaults: AgentConfig['fields'] = [
    field('job', 'Review changes for security problems'),
    field('harness', 'kroker'),
    field('source', 'src_anthropic'),
    field('model', 'claude-sonnet-4'),
    field('budget', 2),
    field('files', 'read'),
    field('thinking', 'high'),
    field('permissions', 'read-only'),
    field('prompt', PROMPT, 'agent', 'Back to the role file'),
    field('banks', 'project only'),
    field('context_budget_tokens', 30000),
    field('shell', 'allowlist'),
    field('validation_retries', 2),
    field('eval_cases', 3),
    field('mode', 'live'),
    field('where', 'kroker'),
    field('timeout', '30m'),
  ]
  const merged = [...defaults]
  for (const f of fields) {
    const at = merged.findIndex((x) => x.name === f.name)
    if (at >= 0) merged[at] = f
    else merged.push(f)
  }
  return {
    agent: agentId,
    fields: merged,
    rules: [],
    what_will_run: [],
    ...over,
  } as AgentConfig
}

const draftBody = (changes: Array<{ field: string; value: unknown }> = []) =>
  HttpResponse.json({
    base_version: 'av_2',
    scope: 'project',
    changes,
    etag: '"ad-1"',
  })

const versionsOk = () =>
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
  })

const harnessesOk = () =>
  HttpResponse.json({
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
  })

async function signIn(
  projectRole: 'developer' | 'tech_lead' = 'tech_lead',
  kind: 'person' | 'agent_session' = 'person',
) {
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
            role: projectRole,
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
    configOver?: Partial<AgentConfig>
  } = {},
) {
  server.use(
    http.get('*/api/v1/agents', () => HttpResponse.json({ items: AGENTS, next_cursor: null })),
    http.get('*/api/v1/agents/:id/config', ({ request }) => {
      const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0] ?? ''
      return HttpResponse.json(configFor(id, opts.configOver))
    }),
    http.get('*/api/v1/agents/:id/draft', () => draftBody(opts.draftChanges ?? [])),
    http.get('*/api/v1/agents/:id/versions', () => versionsOk()),
    http.get('*/api/v1/harnesses', () => harnessesOk()),
  )
}

function makeRouter(initial = '/factory?tab=agents') {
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
  void router.push(initial)
  return router
}

async function mountAt(path = '/factory?tab=agents') {
  const router = makeRouter(path)
  await router.isReady()
  const w = mount(FactoryView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('FactoryAgentsTab (T2103)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    server.use(
      http.post('*/api/v1/gateway-tokens', () =>
        HttpResponse.json({ access_token: 'gwt', expires_in: 300 }),
      ),
    )
  })

  it('the list groups the agents; custom agents carry the new tag and the sub line', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="agents-list"]').text()).toContain('Check')
    expect(w.get('[data-testid="agents-list"]').text()).toContain('Write')
    expect(w.get('[data-testid="agents-list"]').text()).toContain('Change code')
    expect(w.get('[data-testid="agent-item-def_reviewer"]').text()).toContain('Reviewer')
    expect(w.get('[data-testid="agent-sub-def_reviewer"]').text()).toBe(
      'Kroker runs it · claude-sonnet-4',
    )
    expect(w.get('[data-testid="agent-new-custom_scan"]').exists()).toBe(true)
    expect(w.find('[data-testid="agent-new-def_reviewer"]').exists()).toBe(false)
    await w.get('[data-testid="agents-search"]').setValue('planner')
    await flushPromises()
    expect(w.find('[data-testid="agent-item-def_reviewer"]').exists()).toBe(false)
    expect(w.get('[data-testid="agent-item-def_planner"]').exists()).toBe(true)
  })

  it('the dot marks same-family failed, else a thin prompt, else nothing', async () => {
    await signIn()
    mockReads({ configOver: { what_will_run: ['same_family_as_dev'] } })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-dot-def_reviewer"]').classes()).toContain('is-same-family')

    mockReads({ configOver: { what_will_run: ['thin_prompt'] } })
    const { w: thin } = await mountAt()
    expect(thin.get('[data-testid="agent-dot-def_reviewer"]').classes()).toContain('is-thin')

    mockReads({ configOver: { what_will_run: ['no_budget'] } })
    const { w: other } = await mountAt()
    const cls = other.get('[data-testid="agent-dot-def_reviewer"]').classes()
    expect(cls).not.toContain('is-same-family')
    expect(cls).not.toContain('is-thin')
  })

  it('the route query picks the agent by name, template or id; otherwise the reviewer', async () => {
    await signIn()
    mockReads()
    const byId = await mountAt('/factory?tab=agents&agent=dev')
    expect(byId.w.get('[data-testid="agent-item-def_dev"]').attributes('aria-pressed')).toBe('true')
    const byName = await mountAt('/factory?tab=agents&agent=Planner')
    expect(byName.w.get('[data-testid="agent-item-def_planner"]').attributes('aria-pressed')).toBe(
      'true',
    )
    const byRole = await mountAt('/factory?tab=agents&agent=architect')
    expect(
      byRole.w.get('[data-testid="agent-item-def_architect"]').attributes('aria-pressed'),
    ).toBe('true')
    const fallback = await mountAt('/factory?tab=agents&agent=zz_none')
    expect(
      fallback.w.get('[data-testid="agent-item-def_reviewer"]').attributes('aria-pressed'),
    ).toBe('true')
  })

  it('changing the query changes the selection', async () => {
    await signIn()
    mockReads()
    const { w, router } = await mountAt()
    await router.replace({ query: { tab: 'agents', agent: 'dev' } })
    await flushPromises()
    expect(w.get('[data-testid="agent-item-def_dev"]').attributes('aria-pressed')).toBe('true')
  })

  it('the header reads the name, the template chip, the runtime chip and the buttons', async () => {
    await signIn()
    mockReads()
    const { w, router } = await mountAt()
    expect(w.get('[data-testid="agent-name"]').text()).toBe('Reviewer')
    expect(w.get('[data-testid="agent-template"]').text()).toBe('Check')
    expect(w.get('[data-testid="agent-runtime"]').text()).toBe('Kroker runs it')
    await w.get('[data-testid="agent-see-pipeline"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/factory')
    expect(router.currentRoute.value.query.tab).toBe('pipeline')

    const { w: back } = await mountAt()
    await back.get('[data-testid="agent-duplicate"]').trigger('click')
    await flushPromises()
    expect(back.get('[data-testid="agent-builder-modal"]').exists()).toBe(true)
    expect(back.get('[data-testid="builder-title"]').text()).toBe('New agent')
    expect((back.get('[data-testid="builder-name"]').element as HTMLInputElement).value).toBe(
      'reviewer-copy',
    )
    expect((back.get('[data-testid="builder-desc"]').element as HTMLInputElement).value).toBe(
      'Review changes for security problems',
    )
    expect(back.get('[data-testid="builder-primary"]').attributes('disabled')).toBeUndefined()
  })

  it('an unknown harness runtime reads Harness; the note carries the word count', async () => {
    await signIn()
    const harnessAgent = agent({
      id: 'def_reviewer',
      name: 'Reviewer',
      template: 'reviewer',
      runtime: 'harness',
    })
    server.use(
      http.get('*/api/v1/agents', () =>
        HttpResponse.json({ items: [harnessAgent], next_cursor: null }),
      ),
      http.get('*/api/v1/agents/:id/config', () => {
        const config = configFor('def_reviewer')
        return HttpResponse.json({
          ...config,
          fields: config.fields.filter((f) => f.name !== 'harness'),
        })
      }),
      http.get('*/api/v1/agents/:id/draft', () => draftBody()),
      http.get('*/api/v1/agents/:id/versions', () => versionsOk()),
      http.get('*/api/v1/harnesses', () => harnessesOk()),
    )
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-runtime"]').text()).toBe('Harness')
    expect(w.get('[data-testid="agent-note"]').text()).toBe(
      'agents/reviewer/ · 132-word prompt · values come from company → project → this agent; you only change what differs',
    )
  })

  it('a non-custom Change code harness agent reads the harness-role note', async () => {
    await signIn()
    const devAgent = agent({
      id: 'def_dev',
      name: 'Dev',
      template: 'dev',
      runtime: 'harness',
    })
    server.use(
      http.get('*/api/v1/agents', () =>
        HttpResponse.json({ items: [devAgent], next_cursor: null }),
      ),
      http.get('*/api/v1/agents/:id/config', () =>
        HttpResponse.json(
          configFor('def_dev', {}, [field('harness', 'opencode'), field('job', 'Change the code')]),
        ),
      ),
      http.get('*/api/v1/agents/:id/draft', () => draftBody()),
      http.get('*/api/v1/agents/:id/versions', () => versionsOk()),
      http.get('*/api/v1/harnesses', () => harnessesOk()),
    )
    const { w } = await mountAt('/factory?tab=agents&agent=dev')
    expect(w.get('[data-testid="agent-note"]').text()).toBe(
      'agents/dev/agent.yaml · harness role · values come from company → project → this agent; you only change what differs',
    )
  })

  it('a failed config read leaves the sub line without the model', async () => {
    await signIn()
    server.use(
      http.get('*/api/v1/agents', () => HttpResponse.json({ items: AGENTS, next_cursor: null })),
      http.get('*/api/v1/agents/:id/config', () => HttpResponse.error()),
      http.get('*/api/v1/agents/:id/draft', () => draftBody()),
      http.get('*/api/v1/agents/:id/versions', () => versionsOk()),
      http.get('*/api/v1/harnesses', () => harnessesOk()),
    )
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-sub-def_reviewer"]').text()).toBe('Kroker runs it')
  })

  it('the draft bar names the changed fields; 404 leaves no bar', async () => {
    await signIn()
    mockReads({
      draftChanges: [
        { field: 'model', value: 'gpt-5' },
        { field: 'max_turns', value: 30 },
      ],
    })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-draft-bar"]').exists()).toBe(true)
    expect(w.get('[data-testid="agent-draft-text"]').text()).toBe(
      '2 unpublished changes: model, max_turns',
    )
    expect(w.get('[data-testid="agent-draft-discard"]').exists()).toBe(true)
    expect(w.get('[data-testid="agent-draft-measure"]').exists()).toBe(true)
    expect(w.get('[data-testid="agent-draft-publish"]').exists()).toBe(true)

    server.use(http.get('*/api/v1/agents/:id/draft', () => new HttpResponse(null, { status: 404 })))
    const { w: clean } = await mountAt()
    expect(clean.find('[data-testid="agent-draft-bar"]').exists()).toBe(false)
  })

  it('discard sends If-Match, re-reads and clears the bar; refusals toast and re-enable', async () => {
    await signIn()
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    const deletes: Array<string | null> = []
    let configReads = 0
    let discarded = false
    server.use(
      http.delete('*/api/v1/agents/:id/draft', ({ request }) => {
        deletes.push(request.headers.get('If-Match'))
        discarded = true
        return new HttpResponse(null, { status: 204 })
      }),
      http.get('*/api/v1/agents/:id/config', () => {
        configReads += 1
        return HttpResponse.json(configFor('def_reviewer'))
      }),
      http.get('*/api/v1/agents/:id/draft', () =>
        discarded
          ? new HttpResponse(null, { status: 404 })
          : draftBody([{ field: 'model', value: 'gpt-5' }]),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="agent-draft-discard"]').trigger('click')
    await flushPromises()
    expect(deletes).toEqual(['"ad-1"'])
    expect(configReads).toBeGreaterThan(1)
    expect(w.find('[data-testid="agent-draft-bar"]').exists()).toBe(false)

    discarded = false
    server.use(
      http.delete('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json(
          { detail: 'the gateway refused the discard', title: 'x' },
          { status: 500 },
        ),
      ),
    )
    const { w: refused } = await mountAt()
    await refused.get('[data-testid="agent-draft-discard"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the discard')
    expect(
      refused.get('[data-testid="agent-draft-discard"]').attributes('disabled'),
    ).toBeUndefined()

    server.use(http.delete('*/api/v1/agents/:id/draft', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="agent-draft-discard"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not discard the draft')
  })

  it('measure toasts its inbox line and holds for the same agent and etag', async () => {
    await signIn()
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    const posts: Array<{ body: unknown }> = []
    server.use(
      http.post('*/api/v1/agents/:id/draft/measure', () =>
        HttpResponse.json({
          id: 'meas_9',
          agent: 'def_reviewer',
          baseline: 'av_2',
          etag: '"ad-1"',
          state: 'queued',
        }),
      ),
      http.post('*/api/v1/agents/:id/publish', async ({ request }) => {
        posts.push({ body: await request.json() })
        return HttpResponse.json({
          id: 'av_3',
          saved_by: 'usr_dana',
          saved_at: '2026-12-24T10:00:00Z',
          live: true,
        })
      }),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="agent-draft-measure"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Measurement started · the result lands in your Inbox')

    await w.get('[data-testid="agent-draft-publish"]').trigger('click')
    await flushPromises()
    expect(posts).toEqual([{ body: { measurement_id: 'meas_9' } }])
    expect(w.find('[data-testid="agent-publish-confirm"]').exists()).toBe(false)
  })

  it('publishing without a measurement asks first; unmeasured posts the flag', async () => {
    await signIn()
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    const posts: Array<{ body: unknown }> = []
    server.use(
      http.post('*/api/v1/agents/:id/publish', async ({ request }) => {
        posts.push({ body: await request.json() })
        return HttpResponse.json({
          id: 'av_3',
          saved_by: 'usr_dana',
          saved_at: '2026-12-24T10:00:00Z',
          live: true,
        })
      }),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="agent-draft-publish"]').trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(0)
    expect(w.get('[data-testid="agent-publish-confirm"]').text()).toBe(
      'Not measured. Publish anyway? The audit records it.',
    )
    await w.get('[data-testid="agent-publish-cancel"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="agent-publish-confirm"]').exists()).toBe(false)
    await w.get('[data-testid="agent-draft-publish"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="agent-publish-unmeasured"]').trigger('click')
    await flushPromises()
    expect(posts).toEqual([{ body: { unmeasured: true } }])
  })

  it('a measurement held for another agent does not publish this draft directly', async () => {
    await signIn()
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    server.use(
      http.post('*/api/v1/agents/:id/draft/measure', () =>
        HttpResponse.json({
          id: 'meas_9',
          agent: 'def_reviewer',
          baseline: 'av_2',
          etag: '"ad-1"',
          state: 'queued',
        }),
      ),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="agent-draft-measure"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="agent-item-def_qa"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="agent-draft-publish"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-publish-confirm"]').exists()).toBe(true)
  })

  it('a refused measure or publish toasts the detail or the fallback and re-enables', async () => {
    await signIn()
    mockReads({ draftChanges: [{ field: 'model', value: 'gpt-5' }] })
    server.use(
      http.post('*/api/v1/agents/:id/draft/measure', () =>
        HttpResponse.json(
          { detail: 'the gateway refused the measure', title: 'x' },
          { status: 500 },
        ),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="agent-draft-measure"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the measure')
    expect(w.get('[data-testid="agent-draft-measure"]').attributes('disabled')).toBeUndefined()

    server.use(http.post('*/api/v1/agents/:id/draft/measure', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="agent-draft-measure"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not start the measurement')

    server.use(
      http.post('*/api/v1/agents/:id/publish', () =>
        HttpResponse.json(
          { detail: 'the gateway refused the publish', title: 'x' },
          { status: 500 },
        ),
      ),
    )
    const { w: pub } = await mountAt()
    await pub.get('[data-testid="agent-draft-publish"]').trigger('click')
    await flushPromises()
    await pub.get('[data-testid="agent-publish-unmeasured"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the publish')
    expect(pub.get('[data-testid="agent-draft-publish"]').attributes('disabled')).toBeUndefined()

    server.use(http.post('*/api/v1/agents/:id/publish', () => HttpResponse.error()))
    const { w: pubRej } = await mountAt()
    await pubRej.get('[data-testid="agent-draft-publish"]').trigger('click')
    await flushPromises()
    await pubRej.get('[data-testid="agent-publish-unmeasured"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not publish draft')
  })

  it('the nine section tabs read their labels; a draft change dots its section', async () => {
    await signIn()
    mockReads({
      draftChanges: [
        { field: 'thinking', value: 'low' },
        { field: 'max_turns', value: 30 },
      ],
    })
    const { w } = await mountAt()
    const tabs = w.findAll('[data-testid="agent-detail"] [role="tab"]')
    expect(tabs.map((t) => t.text().replace('●', '').trim())).toEqual([
      'Essentials',
      'Model',
      'Instructions',
      'Memory & context',
      'Tools & access',
      'Safety',
      'Output & checks',
      'Execution',
      'Evaluation',
    ])
    expect(tabs[0].attributes('aria-selected')).toBe('true')
    expect(w.get('[data-testid="agent-sec-dot-model"]').exists()).toBe(true)
    expect(w.get('[data-testid="agent-sec-dot-essentials"]').exists()).toBe(true)
    expect(w.find('[data-testid="agent-sec-dot-tools"]').exists()).toBe(false)

    await w.get('[data-testid="agent-sec-tools"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-sec-tools"]').attributes('aria-selected')).toBe('true')
  })

  it('the chosen section stays when switching agents', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    await w.get('[data-testid="agent-sec-memory"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="agent-item-def_qa"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-sec-memory"]').attributes('aria-selected')).toBe('true')
    expect(w.get('[data-testid="agent-fields"]').exists()).toBe(true)
  })

  it('a late config answer for a previous agent never lands', async () => {
    await signIn()
    server.use(
      http.get('*/api/v1/agents', () => HttpResponse.json({ items: AGENTS, next_cursor: null })),
      http.get('*/api/v1/agents/:id/config', ({ request }) => {
        const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0]
        const job = id === 'def_reviewer' ? 'slow reviewer job' : 'fast qa job'
        if (id === 'def_reviewer') {
          return new Promise((resolve) =>
            setTimeout(
              () => resolve(HttpResponse.json(configFor('def_reviewer', {}, [field('job', job)]))),
              120,
            ),
          ) as never
        }
        return HttpResponse.json(configFor(id, {}, [field('job', job)]))
      }),
      http.get('*/api/v1/agents/:id/draft', () => draftBody()),
      http.get('*/api/v1/agents/:id/versions', () => versionsOk()),
      http.get('*/api/v1/harnesses', () => harnessesOk()),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="agent-item-def_qa"]').trigger('click')
    await flushPromises()
    await new Promise((r) => setTimeout(r, 200))
    await flushPromises()
    expect((w.get('[data-testid="agent-input-job"]').element as HTMLInputElement).value).toBe(
      'fast qa job',
    )
  })

  it('new agent button only for canJudge', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="new-agent-btn"]').exists()).toBe(true)

    await signIn('tech_lead', 'agent_session')
    mockReads()
    const { w: agentView } = await mountAt()
    expect(agentView.find('[data-testid="new-agent-btn"]').exists()).toBe(false)
  })
})
