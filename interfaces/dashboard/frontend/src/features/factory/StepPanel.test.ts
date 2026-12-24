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

// T2102 RED: the step panel (v14 §7.5; FR-FAC-011..015, FR-CON-012;
// P:1292-1321, P:4815-4900). Phase, name and purpose; the check warning with
// its one-click fix; the agents' rows and the routing change flow; the facts
// grid; gate policies; the actions; and the moved-model live strip. The
// columns are PhaseColumns.test.ts's.

const server = useMswServer()

type Pipeline = components['schemas']['Pipeline']
type Step = Pipeline['stages'][number]['steps'][number]

const pipeline = (over: Partial<Pipeline> & { id: string; name: string }): Pipeline =>
  ({
    scope: 'instance',
    live: { version: 'ver_2', moved_at: '2026-12-20T10:00:00Z' },
    last_change: null,
    ...over,
  }) as Pipeline

const stage = (s: 'understand' | 'design' | 'build' | 'ship', steps: Step[]) => ({
  stage: s,
  steps,
})

const RICH = pipeline({
  id: 'def_standard',
  name: 'default',
  stages: [
    stage('understand', [
      { key: 'intake', who: 'coordinator', fixed: true },
      { key: 'research', who: 'researcher' },
    ]),
    stage('design', [
      {
        key: 'clarify',
        who: 'researcher',
        gate: { policy: 'asks_if_unsure', deciding_role: 'person' },
      },
    ]),
    stage('build', [
      { key: 'plan', who: 'builder', gate: { policy: 'always_asks', deciding_role: 'person' } },
      { key: 'lint_shim', who: 'reviewer', shadow: true },
      { key: 'zz_custom', who: 'builder' },
      { key: 'code', who: 'builder' },
    ]),
    stage('ship', [
      { key: 'merge', who: 'builder', gate: { policy: 'never_asks', deciding_role: 'person' } },
      { key: 'deploy', who: 'builder', gate: { policy: 'always_asks', deciding_role: 'person' } },
    ]),
  ],
})

const OTHER = pipeline({ id: 'def_other', name: 'second_one', stages: [] })

const routingState = {
  items: [
    { role: 'dev', model: 'claude-sonnet-4', source: 'src_anthropic', fallback: 'gpt-5' },
    { role: 'research', model: 'gpt-5-mini', source: 'src_openai' },
  ],
  check: {
    ok: false,
    findings: [
      {
        role: 'reviewer',
        detail: 'Checks never run on the dev model family',
        fix: { model: 'gpt-5', source: 'src_openai' },
      },
    ],
  },
  etag: '"r-1"',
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

const deciders = {
  project_id: 'prj_billing',
  mappings: [
    { decision_kind: 'gate.plan', role: 'product_owner' },
    { decision_kind: 'gate.merge', role: 'tech_lead' },
    { decision_kind: 'gate.deploy', role: 'owner' },
    { decision_kind: 'clarify', role: 'product_owner' },
    { decision_kind: 'tool.escalation', role: 'tech_lead' },
  ],
}

const members = {
  items: [
    {
      id: 'mem_1',
      person: { id: 'usr_ann', kind: 'person', display_name: 'Ann' },
      role: 'tech_lead',
    },
    {
      id: 'mem_2',
      person: { id: 'usr_raj', kind: 'person', display_name: 'Raj' },
      role: 'tech_lead',
    },
    {
      id: 'mem_3',
      person: { id: 'usr_mia', kind: 'person', display_name: 'Mia' },
      role: 'product_owner',
    },
  ],
  next_cursor: null,
}

// The gateway's routing is mutated by the writes; each case starts afresh.
const freshRouting = structuredClone(routingState)

const draftBody = () =>
  HttpResponse.json({
    etag: '"d-1"',
    base_version: 'ver_2',
    change_count: 0,
    changes: { added_steps: [], steps_made_live: [], removed_steps: [], gate_policy_changes: [] },
    definition: RICH,
  })

let routingGets: string[] = []

async function signIn(
  projectRole: 'developer' | 'tech_lead' | 'owner' = 'tech_lead',
  selected: string | null = 'prj_billing',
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
          { project: { id: 'prj_atlas', name: 'Atlas' }, description: 'Atlas', role: 'developer' },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = selected
  return auth
}

function mockReads(opts: { withDraft?: boolean } = {}) {
  routingGets = []
  server.use(
    http.get('*/api/v1/pipelines', () =>
      HttpResponse.json({ items: [RICH, OTHER], next_cursor: null }),
    ),
    http.get('*/api/v1/pipelines/:id/draft', () =>
      opts.withDraft === false ? new HttpResponse(null, { status: 404 }) : draftBody(),
    ),
    http.get('*/api/v1/pipelines/:id/versions', () =>
      HttpResponse.json({ items: [], next_cursor: null }),
    ),
    http.get('*/api/v1/models/routing', () => {
      routingGets.push('get')
      return HttpResponse.json(routingState)
    }),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({ items: sources, page: { next_cursor: null } }),
    ),
    http.get('*/api/v1/projects/prj_billing/deciders', () => HttpResponse.json(deciders)),
    http.get('*/api/v1/projects/prj_billing/members', () => HttpResponse.json(members)),
  )
}

function makeRouter(initial = '/factory?tab=pipeline') {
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

async function mountAt(path = '/factory?tab=pipeline') {
  const router = makeRouter(path)
  await router.isReady()
  const w = mount(FactoryView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('StepPanel (T2102)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    Object.assign(routingState, structuredClone(freshRouting))
  })

  it('the panel reads the phase, the name, the purpose and the tech line', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    const panel = w.get('[data-testid="step-inspector"]')
    expect(panel.text()).toContain('Build')
    expect(w.get('[data-testid="step-panel-name"]').text()).toBe('Code')
    expect(w.get('[data-testid="step-panel-purpose"]').text()).toBe(
      'Writes code task by task; each task is tested and reviewed, with up to 2 fix attempts.',
    )
    expect(w.get('[data-testid="step-tech"]').text()).toBe('node code')

    await w.get('[data-testid="step-zz_custom"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="step-panel-name"]').text()).toBe('zz_custom')
    expect(w.find('[data-testid="step-panel-purpose"]').exists()).toBe(false)
  })

  it('the check finding warns on the code step; Fix puts the finding fix', async () => {
    await signIn()
    mockReads()
    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    server.use(
      http.put('*/api/v1/models/routing', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        routingState.items = [
          ...routingState.items,
          { role: 'reviewer', model: 'gpt-5', source: 'src_openai' },
        ]
        routingState.check = { ok: true, findings: [] }
        routingState.etag = '"r-2"'
        return HttpResponse.json(routingState)
      }),
    )
    const ui = useUiStore()
    const { w } = await mountAt()

    expect(w.get('[data-testid="step-warning"]').text()).toContain(
      'Checks never run on the dev model family',
    )
    await w.get('[data-testid="step-fix"]').trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"r-1"')
    const items = (puts[0].body as { items: Array<{ role: string }> }).items
    expect(items).toContainEqual({ role: 'reviewer', model: 'gpt-5', source: 'src_openai' })
    expect(ui.toasts.at(-1)?.msg).toBe('reviewer → gpt-5 · src_openai · new runs use it')
    expect(w.find('[data-testid="step-warning"]').exists()).toBe(false)
  })

  it('the agents rows read role, model and flag; Change needs owner or tech lead', async () => {
    await signIn('developer')
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-agent-dev"]').text()).toContain('claude-sonnet-4')
    expect(w.get('[data-testid="step-agent-reviewer"]').text()).toContain('—')
    expect(w.get('[data-testid="step-agent-reviewer"]').text()).toContain(
      'Checks never run on the dev model family',
    )
    expect(w.get('[data-testid="step-agent-qa"]').text()).toContain('—')
    expect(w.find('[data-testid="step-change-dev"]').exists()).toBe(false)

    await signIn('tech_lead')
    mockReads()
    const { w: lead } = await mountAt()
    expect(lead.get('[data-testid="step-change-dev"]').exists()).toBe(true)

    // Under "All projects" the header still names a project, and it is that
    // project's routing the panel changes.
    await signIn('tech_lead', null)
    mockReads()
    const { w: unselected } = await mountAt()
    expect(unselected.get('[data-testid="step-change-dev"]').exists()).toBe(true)
    await unselected.get('[data-testid="scope-instance"]').trigger('click')
    await flushPromises()
    expect(unselected.find('[data-testid="step-change-dev"]').exists()).toBe(false)
  })

  it('Change opens the model pills; picking one puts the routing and lands the toast', async () => {
    await signIn()
    mockReads()
    const puts: Array<{ ifMatch: string | null; body: unknown; project: string | null }> = []
    server.use(
      http.put('*/api/v1/models/routing', async ({ request }) => {
        puts.push({
          ifMatch: request.headers.get('If-Match'),
          body: await request.json(),
          project: new URL(request.url).searchParams.get('project'),
        })
        routingState.items = [
          ...routingState.items,
          { role: 'reviewer', model: 'gpt-5', source: 'src_openai' },
        ]
        routingState.check = { ok: true, findings: [] }
        routingState.etag = '"r-2"'
        return HttpResponse.json(routingState)
      }),
    )
    const ui = useUiStore()
    const { w } = await mountAt()

    const change = w.get('[data-testid="step-change-reviewer"]')
    expect(change.text()).toBe('Change')
    await change.trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="step-change-reviewer"]').text()).toBe('Close')
    expect(w.get('[data-testid="model-option-src_anthropic-claude-sonnet-4"]').exists()).toBe(true)
    expect(w.get('[data-testid="model-option-src_anthropic-claude-haiku-4"]').exists()).toBe(true)
    expect(w.get('[data-testid="model-option-src_openai-gpt-5"]').exists()).toBe(true)
    expect(w.get('[data-testid="model-option-src_openai-gpt-5-mini"]').exists()).toBe(true)
    expect(w.find('[data-testid="model-option-src_lab_only-llama-4"]').exists()).toBe(false)
    expect(w.get('[data-testid="model-option-src_openai-gpt-5"]').attributes('aria-pressed')).toBe(
      'false',
    )

    await w.get('[data-testid="model-option-src_openai-gpt-5"]').trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"r-1"')
    expect(puts[0].project).toBe('prj_billing')
    expect((puts[0].body as { items: unknown[] }).items).toEqual([
      { role: 'dev', model: 'claude-sonnet-4', source: 'src_anthropic', fallback: 'gpt-5' },
      { role: 'research', model: 'gpt-5-mini', source: 'src_openai' },
      { role: 'reviewer', model: 'gpt-5', source: 'src_openai' },
    ])
    expect(ui.toasts.at(-1)?.msg).toBe('reviewer → gpt-5 · src_openai · new runs use it')
    expect(w.get('[data-testid="step-change-reviewer"]').text()).toBe('Change')
    expect(w.find('[data-testid="model-option-src_openai-gpt-5"]').exists()).toBe(false)
    expect(w.get('[data-testid="step-agent-reviewer"]').text()).toContain('gpt-5')
    expect(w.find('[data-testid="step-warning"]').exists()).toBe(false)
  })

  it('a stale routing put re-reads the routing', async () => {
    await signIn()
    mockReads()
    server.use(
      http.put('*/api/v1/models/routing', () =>
        HttpResponse.json({ detail: 'stale', title: 'stale_if_match' }, { status: 412 }),
      ),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="step-change-dev"]').trigger('click')
    await flushPromises()
    expect(
      w
        .get('[data-testid="model-option-src_anthropic-claude-sonnet-4"]')
        .attributes('aria-pressed'),
    ).toBe('true')
    const gets = routingGets.length
    await w.get('[data-testid="model-option-src_openai-gpt-5"]').trigger('click')
    await flushPromises()
    expect(routingGets.length).toBeGreaterThan(gets)
    expect(w.get('[data-testid="step-change-dev"]').attributes('disabled')).toBeUndefined()
  })

  it('a refused or rejected routing change toasts the detail or the fallback and re-enables', async () => {
    await signIn()
    mockReads()
    server.use(
      http.put('*/api/v1/models/routing', () =>
        HttpResponse.json(
          { detail: 'the gateway refused the routing', title: 'x' },
          { status: 500 },
        ),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="step-change-dev"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="model-option-src_openai-gpt-5"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the routing')
    expect(w.get('[data-testid="step-change-dev"]').attributes('disabled')).toBeUndefined()

    server.use(http.put('*/api/v1/models/routing', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="step-change-dev"]').trigger('click')
    await flushPromises()
    await rejected.get('[data-testid="model-option-src_openai-gpt-5"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not change the routing')
    expect(rejected.get('[data-testid="step-change-dev"]').attributes('disabled')).toBeUndefined()
  })

  it('the facts grid reads done-by, deciders and memory, and invents nothing', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()

    await w.get('[data-testid="step-intake"]').trigger('click')
    await flushPromises()
    let facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Done by')
    expect(facts).toContain('Automatic · no model cost')
    expect(facts).not.toContain('Decides')

    await w.get('[data-testid="step-plan"]').trigger('click')
    await flushPromises()
    facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Decides')
    expect(facts).toContain('Product owner · Mia')
    expect(facts).toContain('Reads project memory')

    await w.get('[data-testid="step-clarify"]').trigger('click')
    await flushPromises()
    facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Asks')
    expect(facts).toContain('Product owner · Mia')

    await w.get('[data-testid="step-merge"]').trigger('click')
    await flushPromises()
    facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Tech lead · Ann')
    expect(facts).toContain('Raj')

    await w.get('[data-testid="step-research"]').trigger('click')
    await flushPromises()
    facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Reads leads only')

    await w.get('[data-testid="step-code"]').trigger('click')
    await flushPromises()
    facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Tech lead · Ann, Raj')
    expect(facts).not.toContain('Done by')
    expect(facts).not.toContain('Can touch')
    expect(facts).not.toContain('30 days')
  })

  it('a failing directory degrades: the role alone, or no decides row', async () => {
    await signIn()
    mockReads()
    server.use(
      http.get('*/api/v1/projects/prj_billing/members', () =>
        HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 }),
      ),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="step-plan"]').trigger('click')
    await flushPromises()
    const facts = w.get('[data-testid="step-facts"]').text()
    expect(facts).toContain('Product owner')
    expect(facts).not.toContain('Mia')

    server.use(
      http.get('*/api/v1/projects/prj_billing/deciders', () =>
        HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 }),
      ),
    )
    const { w: bare } = await mountAt()
    await bare.get('[data-testid="step-plan"]').trigger('click')
    await flushPromises()
    expect(bare.get('[data-testid="step-facts"]').text()).not.toContain('Decides')
  })

  it('gated steps offer the policy buttons; merge and deploy drop asks-if-unsure', async () => {
    await signIn()
    mockReads()
    const patches: Array<{ ifMatch: string | null; body: unknown }> = []
    server.use(
      http.patch('*/api/v1/pipelines/:id/draft', async ({ request }) => {
        patches.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        return HttpResponse.json({
          etag: '"d-2"',
          base_version: 'ver_2',
          change_count: 1,
          changes: {
            added_steps: [],
            steps_made_live: [],
            removed_steps: [],
            gate_policy_changes: [{ step: 'plan', policy: 'never_asks' }],
          },
          definition: RICH,
        })
      }),
    )
    const { w } = await mountAt()

    await w.get('[data-testid="step-plan"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="gate-policy-always_asks"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="gate-policy-asks_if_unsure"]').exists()).toBe(true)
    await w.get('[data-testid="gate-policy-never_asks"]').trigger('click')
    await flushPromises()
    expect(patches).toHaveLength(1)
    expect(patches[0].ifMatch).toBe('"d-1"')
    expect(patches[0].body).toEqual({
      gate_policy_changes: [{ step: 'plan', policy: 'never_asks' }],
    })

    await w.get('[data-testid="step-merge"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="gate-policy-always_asks"]').exists()).toBe(true)
    expect(w.get('[data-testid="gate-policy-never_asks"]').exists()).toBe(true)
    expect(w.find('[data-testid="gate-policy-asks_if_unsure"]').exists()).toBe(false)
  })

  it('a draft edit that never reaches the gateway says so', async () => {
    await signIn()
    mockReads()
    server.use(http.patch('*/api/v1/pipelines/:id/draft', () => HttpResponse.error()))
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="step-research"]').trigger('click')
    await w.get('[data-testid="step-remove-btn"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Draft update refused')
  })

  it('a non-judge reads the policy text and gets no buttons', async () => {
    await signIn('tech_lead', 'prj_billing', 'agent_session')
    mockReads()
    const { w } = await mountAt()
    await w.get('[data-testid="step-plan"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="gate-policy-read"]').text()).toContain('always asks')
    expect(w.find('[data-testid="gate-policy-always_asks"]').exists()).toBe(false)
    expect(w.find('[data-testid="step-remove-btn"]').exists()).toBe(false)
  })

  it('the actions: agent settings navigates, go-live and remove patch the draft', async () => {
    await signIn()
    mockReads()
    const patches: Array<{ body: unknown }> = []
    server.use(
      http.patch('*/api/v1/pipelines/:id/draft', async ({ request }) => {
        patches.push({ body: await request.json() })
        return HttpResponse.json({
          etag: '"d-2"',
          base_version: 'ver_2',
          change_count: 1,
          changes: {
            added_steps: [],
            steps_made_live: [],
            removed_steps: [],
            gate_policy_changes: [],
          },
          definition: RICH,
        })
      }),
    )
    const { w, router } = await mountAt()

    await w.get('[data-testid="step-agent-settings"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/factory')
    expect(router.currentRoute.value.query.tab).toBe('agents')
    expect(router.currentRoute.value.query.agent).toBe('dev')

    const { w: w2 } = await mountAt()
    await w2.get('[data-testid="step-lint_shim"]').trigger('click')
    await flushPromises()
    await w2.get('[data-testid="step-go-live-btn"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({ steps_made_live: ['lint_shim'] })

    await w2.get('[data-testid="step-code"]').trigger('click')
    await flushPromises()
    await w2.get('[data-testid="step-remove-btn"]').trigger('click')
    await flushPromises()
    expect(w2.get('[data-testid="step-remove-error"]').text()).toBe(
      'Analyze and Merge need its output. Use another pipeline instead.',
    )
    expect(patches).toHaveLength(1)

    await w2.get('[data-testid="step-research"]').trigger('click')
    await flushPromises()
    await w2.get('[data-testid="step-remove-btn"]').trigger('click')
    await flushPromises()
    expect(patches.at(-1)?.body).toEqual({ removed_steps: ['research'] })
  })

  it('with no draft, a model change turns the strip into the moved line with Measure', async () => {
    await signIn()
    mockReads({ withDraft: false })
    server.use(
      http.put('*/api/v1/models/routing', async () => {
        routingState.items = [
          ...routingState.items,
          { role: 'reviewer', model: 'gpt-5', source: 'src_openai' },
        ]
        routingState.check = { ok: true, findings: [] }
        routingState.etag = '"r-2"'
        return HttpResponse.json(routingState)
      }),
    )
    const { w, router } = await mountAt()

    await w.get('[data-testid="step-change-dev"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="model-option-src_openai-gpt-5"]').trigger('click')
    await flushPromises()

    const strip = w.get('[data-testid="pipeline-live-strip"]')
    expect(strip.text()).toContain('You moved dev to gpt-5 · src_openai')
    expect(strip.text()).toContain('just now · not measured')
    expect(w.find('[data-testid="pipeline-history-btn"]').exists()).toBe(false)
    await w.get('[data-testid="pipeline-measure-link"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/compare')

    await w.get('[data-testid="pipeline-option-def_other"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="pipeline-live-strip"]').text()).not.toContain('You moved')
    expect(w.get('[data-testid="pipeline-history-btn"]').exists()).toBe(true)
  })
})
