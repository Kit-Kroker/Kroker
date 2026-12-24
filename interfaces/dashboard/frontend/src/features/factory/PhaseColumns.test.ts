import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import FactoryView from './FactoryView.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2102 RED: the phase columns (v14 §7.3, §7.4; FR-FAC-011, FR-FAC-012,
// FR-CON-012; P:1262-1291). The legend, the four columns with their subs and
// arrows, the step cards' names, who lines, gate badges, marks and flags,
// and the quiet degradation of the project reads. The step panel is
// StepPanel.test.ts's.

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
      { key: 'context', who: 'researcher' },
      { key: 'seed.spec', who: 'builder' },
      {
        key: 'clarify',
        who: 'researcher',
        gate: { policy: 'asks_if_unsure', deciding_role: 'person' },
      },
      { key: 'architecture', who: 'researcher' },
    ]),
    stage('build', [
      { key: 'plan', who: 'builder', gate: { policy: 'always_asks', deciding_role: 'person' } },
      { key: 'plan-check', who: 'builder' },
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

const routing = {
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
    { decision_kind: 'gate.architecture', role: 'tech_lead' },
    { decision_kind: 'gate.plan', role: 'product_owner' },
    { decision_kind: 'gate.merge', role: 'tech_lead' },
    { decision_kind: 'gate.deploy', role: 'owner' },
    { decision_kind: 'clarify', role: 'product_owner' },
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

let routingHits: string[] = []

function mockReads(
  opts: {
    routing?: () => ReturnType<typeof HttpResponse.json>
    decidersMembers?: boolean
  } = {},
) {
  routingHits = []
  server.use(
    http.get('*/api/v1/pipelines', () => HttpResponse.json({ items: [RICH], next_cursor: null })),
    http.get('*/api/v1/pipelines/:id/draft', () =>
      HttpResponse.json({
        etag: '"d-1"',
        base_version: 'ver_2',
        change_count: 0,
        changes: {
          added_steps: [],
          steps_made_live: [],
          removed_steps: [],
          gate_policy_changes: [],
        },
        definition: RICH,
      }),
    ),
    http.get('*/api/v1/pipelines/:id/versions', () =>
      HttpResponse.json({ items: [], next_cursor: null }),
    ),
    http.get('*/api/v1/models/routing', ({ request }) => {
      routingHits.push(new URL(request.url).searchParams.get('project') ?? '')
      const answer = opts.routing ? opts.routing() : HttpResponse.json(routing)
      return answer
    }),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({ items: sources, page: { next_cursor: null } }),
    ),
    http.get('*/api/v1/projects/prj_billing/deciders', () =>
      opts.decidersMembers === false
        ? HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 })
        : HttpResponse.json(deciders),
    ),
    http.get('*/api/v1/projects/prj_billing/members', () =>
      opts.decidersMembers === false
        ? HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 })
        : HttpResponse.json(members),
    ),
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

describe('PhaseColumns (T2102)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the legend names the four marks; the note sits under the columns', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    const legend = w.get('[data-testid="phase-legend"]')
    expect(legend.text()).toContain('agent')
    expect(legend.text()).toContain('automatic')
    expect(legend.text()).toContain('✋ a person decides')
    expect(legend.text()).toContain('shadow: watches, does not decide')
    expect(w.text()).toContain(
      'Click a step to see who does it and who decides. Changes go into a draft; Publish makes a new version for new runs. Wiring and data types live in Detailed.',
    )
    expect(w.findAll('[data-testid="phase-arrow"]').map((a) => a.text())).toEqual(['→', '→', '→'])
  })

  it('one column per stage with its label and sub', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="phase-understand"]').text()).toContain('Understand')
    expect(w.get('[data-testid="phase-understand"]').text()).toContain('what is asked')
    expect(w.get('[data-testid="phase-design"]').text()).toContain('Design')
    expect(w.get('[data-testid="phase-design"]').text()).toContain('how to build it')
    expect(w.get('[data-testid="phase-build"]').text()).toContain('Build')
    expect(w.get('[data-testid="phase-build"]').text()).toContain('code and checks')
    expect(w.get('[data-testid="phase-ship"]').text()).toContain('Ship')
    expect(w.get('[data-testid="phase-ship"]').text()).toContain('merge and release')
  })

  it('cards read the step names and their who lines over the routing', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-intake"]').text()).toContain('Intake')
    expect(w.get('[data-testid="step-name-code"]').text()).toBe('Code')
    expect(w.get('[data-testid="step-who-intake"]').text()).toBe('Automatic')
    expect(w.get('[data-testid="step-who-seed.spec"]').text()).toBe('Your input')
    expect(w.get('[data-testid="step-who-code"]').text()).toBe('dev · claude-sonnet-4')
    expect(w.get('[data-testid="step-who-research"]').text()).toBe('research · gpt-5-mini')
    expect(w.get('[data-testid="step-who-plan"]').text()).toBe('planner')
    expect(w.get('[data-testid="step-who-zz_custom"]').text()).toBe('builder')
  })

  it("gate badges carry the deciders' role; never_asks shows none", async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-gate-plan"]').text()).toBe('✋ Product owner')
    expect(w.get('[data-testid="step-gate-deploy"]').text()).toBe('✋ Owner')
    expect(w.get('[data-testid="step-gate-clarify"]').text()).toBe('✋ Product owner · if unsure')
    expect(w.find('[data-testid="step-gate-merge"]').exists()).toBe(false)
    expect(w.find('[data-testid="step-gate-research"]').exists()).toBe(false)
  })

  it('the marks line joins loop, context and shadow', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-marks-plan"]').text()).toBe('↻ up to 2 revisions')
    expect(w.get('[data-testid="step-marks-architecture"]').text()).toBe('↻ up to 2 revisions')
    expect(w.get('[data-testid="step-marks-context"]').text()).toBe('only for existing repos')
    expect(w.get('[data-testid="step-marks-lint_shim"]').text()).toBe('shadow')
    expect(w.find('[data-testid="step-marks-code"]').exists()).toBe(false)
  })

  it('the code card carries the check flag; other cards none', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-flag-code"]').exists()).toBe(true)
    expect(w.find('[data-testid="step-flag-research"]').exists()).toBe(false)
    expect(w.find('[data-testid="step-flag-reviewer"]').exists()).toBe(false)
  })

  it('the code step is selected by default; a click moves the press; shadow reads its class', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-code"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="step-intake"]').attributes('aria-pressed')).toBe('false')
    await w.get('[data-testid="step-plan"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="step-plan"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="step-code"]').attributes('aria-pressed')).toBe('false')
    expect(w.get('[data-testid="step-lint_shim"]').classes()).toContain('is-shadow')
    expect(w.get('[data-testid="add-step-build"]').exists()).toBe(true)
  })

  it('add-step buttons only for canJudge', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(w.get('[data-testid="add-step-understand"]').exists()).toBe(true)

    await signIn('tech_lead', 'prj_billing', 'agent_session')
    const { w: agent } = await mountAt()
    expect(agent.find('[data-testid="add-step-understand"]').exists()).toBe(false)
  })

  it('instance scope reads no project state; roles show without models', async () => {
    await signIn()
    mockReads()
    const { w } = await mountAt()
    expect(routingHits).toEqual(['prj_billing'])

    await w.get('[data-testid="scope-instance"]').trigger('click')
    await flushPromises()
    expect(routingHits).toHaveLength(1)
    expect(w.get('[data-testid="step-who-code"]').text()).toBe('dev')
    expect(w.find('[data-testid="step-flag-code"]').exists()).toBe(false)
  })

  it('a failing routing or directory read degrades quietly, never blocking the columns', async () => {
    await signIn()
    mockReads({ decidersMembers: false })
    server.use(
      http.get('*/api/v1/models/routing', () =>
        HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 }),
      ),
    )
    const { w } = await mountAt()
    expect(w.get('[data-testid="step-code"]').exists()).toBe(true)
    expect(w.get('[data-testid="step-who-code"]').text()).toBe('dev')
    expect(w.find('[data-testid="step-flag-code"]').exists()).toBe(false)
    expect(w.get('[data-testid="step-gate-plan"]').text()).toBe('✋ a person')
    expect(w.get('[data-testid="step-gate-deploy"]').text()).toBe('✋ a person')
  })

  it('a late routing answer for a previous project never lands', async () => {
    await signIn()
    server.use(
      http.get('*/api/v1/pipelines', () => HttpResponse.json({ items: [RICH], next_cursor: null })),
      http.get('*/api/v1/pipelines/:id/draft', () =>
        HttpResponse.json({
          etag: '"d-1"',
          base_version: 'ver_2',
          change_count: 0,
          changes: {
            added_steps: [],
            steps_made_live: [],
            removed_steps: [],
            gate_policy_changes: [],
          },
          definition: RICH,
        }),
      ),
      http.get('*/api/v1/pipelines/:id/versions', () =>
        HttpResponse.json({ items: [], next_cursor: null }),
      ),
      http.get('*/api/v1/models/routing', ({ request }) => {
        const project = new URL(request.url).searchParams.get('project')
        const model = project === 'prj_billing' ? 'zz-slow-model' : 'fast-model'
        if (project === 'prj_billing') {
          return new Promise((resolve) =>
            setTimeout(
              () =>
                resolve(
                  HttpResponse.json({
                    ...routing,
                    items: [{ role: 'dev', model, source: 'src_anthropic' }],
                  }),
                ),
              120,
            ),
          ) as never
        }
        return HttpResponse.json({
          ...routing,
          items: [{ role: 'dev', model, source: 'src_anthropic' }],
        })
      }),
    )
    const auth = await signIn()
    const { w } = await mountAt()

    auth.selectedProjectId = 'prj_atlas'
    await flushPromises()
    await new Promise((r) => setTimeout(r, 200))
    await flushPromises()

    expect(w.get('[data-testid="step-who-code"]').text()).toBe('dev · fast-model')
  })
})
