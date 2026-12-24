import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import AgentBuilderModal from './AgentBuilderModal.vue'

// T2105 RED: the configure panel (v14 §10.4). The empty state, the draft
// fields with their kinds and io, triggers and run-as for automations, the
// instruction word count, models with the ADR-6 refusals, the harness picker
// for do, the problem and asks chips, access, integrations, skills and the
// two memory switches.

const server = useMswServer()

const AGENTS = [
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
  },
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
  },
]

const HARNESS_ITEMS = [
  ['hrn_claude', 'Claude Code', '2.1.0', true, false, true, true, 'installed'],
  ['hrn_opencode', 'OpenCode', '0.6.0', false, false, false, true, 'installed'],
  ['hrn_aider', 'Aider', '0.3.0', true, true, true, true, 'benchmark missing'],
  ['hrn_codex', 'Codex CLI', '1.0.0', true, true, true, true, 'registry'],
  ['hrn_gemini', 'Gemini CLI', '0.9.0', true, true, true, false, 'registry'],
].map(([id, name, version, limits, asks, visible, cost, status]) => ({
  id,
  name,
  detail: { version, pinned: false, rule_layers: [] },
  limits_access: limits,
  asks_a_person: asks,
  session_visible: visible,
  counts_cost: cost,
  status,
  used_by: [],
  benchmark: { adapter: true, verified_case: true },
}))

const SOURCES = [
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
    http.get('*/api/v1/agents/:id/config', ({ request }) => {
      const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0]
      return HttpResponse.json({
        agent: id,
        fields: id === 'def_dev' ? [{ name: 'model', value: 'glm-5.3', source: 'project' }] : [],
        rules: [],
        what_will_run: [],
      })
    }),
    http.get('*/api/v1/harnesses', () =>
      HttpResponse.json({ items: HARNESS_ITEMS, next_cursor: null }),
    ),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({ items: SOURCES, page: { next_cursor: null } }),
    ),
  )
}

async function mountModal(props: Record<string, unknown> = {}) {
  const w = mount(AgentBuilderModal, {
    props: { open: true, mode: 'agent', projectId: 'prj_billing', ...props },
  })
  await flushPromises()
  return w
}

async function send(w: ReturnType<typeof mount>, text: string) {
  await w.get('[data-testid="builder-input"]').setValue(text)
  await w.get('[data-testid="builder-send"]').trigger('click')
  await flushPromises()
}

async function pickChip(w: ReturnType<typeof mount>, label: string) {
  const chip = w.findAll('[data-testid="builder-chip"]').find((c) => c.text() === label)
  if (!chip) throw new Error(`no chip ${label}`)
  await chip.trigger('click')
  await flushPromises()
}

describe('BuilderConfigure (T2105)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('without a draft the panel hints, names the placement and lists the allowed kinds with io', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'step', stage: 'build', after: 'Code' })
    expect(w.get('[data-testid="builder-hint"]').text()).toBe(
      'The draft appears here as you describe it.',
    )
    expect(w.text()).toContain('Build · after Code')
    expect(w.text()).toMatch(/Do\s*plan → code change and test run/)
    expect(w.text()).toMatch(/Check\s*work → pass or fail with findings/)
    expect(w.text()).not.toContain('request and code map')

    const ship = await mountModal({ mode: 'step', stage: 'ship', after: 'Deploy' })
    expect(ship.text()).toContain('Ship · after Deploy')
    const agent = await mountModal({ mode: 'agent' })
    expect(agent.text()).toContain('Not placed yet; add it to a pipeline or an automation later')
    const automation = await mountModal({ mode: 'automation' })
    expect(automation.text()).toContain('Runs on a trigger, outside the pipeline')
  })

  it('a draft reads the name, description, allowed kind chips with io', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'step', stage: 'build', after: 'Code' })
    await send(w, 'Check every change for security problems')
    expect((w.get('[data-testid="builder-name"]').element as HTMLInputElement).value).toBe(
      'security-check',
    )
    expect((w.get('[data-testid="builder-desc"]').element as HTMLInputElement).value).toContain(
      'Check every change for security problems',
    )
    expect(w.get('[data-testid="builder-kind-check"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="builder-kind-do"]').exists()).toBe(true)
    expect(w.find('[data-testid="builder-kind-ask"]').exists()).toBe(false)
    expect(w.get('[data-testid="builder-io"]').text()).toBe('work → pass or fail with findings')
    expect(w.get('[data-testid="builder-pane"]').exists()).toBe(true)
    expect(w.text()).toContain(
      'Context, safety and execution keep the project defaults; change them on the agent’s page after it is created.',
    )
  })

  it('the instructions row counts its words and marks thin drafts', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Check every change for security problems')
    const words = w.get('[data-testid="builder-words"]').text()
    expect(words).toMatch(/\d+ words · drafted by Kroker, edit freely/)
    const count = Number(words.split(' ')[0])
    expect(count).toBeGreaterThanOrEqual(60)
    expect(w.get('[data-testid="builder-words"]').classes()).not.toContain('is-thin')

    await w.get('[data-testid="builder-instructions"]').setValue('Too short.')
    await flushPromises()
    expect(w.get('[data-testid="builder-words"]').classes()).toContain('is-thin')
  })

  it('models offer the project default and the connected pills; checks refuse the dev family', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Check every change for security problems')
    await pickChip(w, 'Only comment on the PR')
    expect(w.get('[data-testid="builder-model-default"]').text()).toBe('Project default')
    expect(
      w
        .get('[data-testid="builder-model-src_anthropic-claude-sonnet-4-6"]')
        .attributes('aria-pressed'),
    ).toBe('true')
    expect(
      w.get('[data-testid="builder-model-src_zai-glm-5.3"]').attributes('disabled'),
    ).toBeDefined()
    expect(w.get('[data-testid="builder-model-src_zai-glm-5.3"]').attributes('title')).toBe(
      'Checks never run on dev’s model family (ADR-6)',
    )
    expect(w.get('[data-testid="builder-model-default"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="builder-model-src_lab_only-llama-4"]').exists()).toBe(false)
  })

  it('a non-check model row enables the default and every connected model', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Look up how competitors solve this')
    await pickChip(w, 'The web')
    expect(w.get('[data-testid="builder-model-default"]').attributes('disabled')).toBeUndefined()
    expect(
      w.get('[data-testid="builder-model-src_zai-glm-5.3"]').attributes('disabled'),
    ).toBeUndefined()
    expect(w.get('[data-testid="builder-model-default"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="builder-model-src_zai-glm-5.3"]').attributes('aria-pressed')).toBe(
      'false',
    )
  })

  it('a do draft shows the harness card, the picker and the registry count', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Update the README and API docs to match the change')
    await pickChip(w, 'Claude Code')
    const selected = w.get('[data-testid="builder-harness-selected"]').text()
    expect(selected).toContain('Claude Code')
    expect(selected).toContain('2.1.0')
    expect(selected).toContain('Limits access')
    expect(selected).toContain('Can ask a person')
    expect(selected).toContain('Session visible')
    expect(selected).toContain('Counts cost')
    expect(selected).toContain('✕')
    expect(w.get('[data-testid="builder-harness-count"]').text()).toBe(
      '5 in the registry · 2 installed',
    )
    await w.get('[data-testid="builder-harness-search"]').setValue('codex')
    await flushPromises()
    expect(w.get('[data-testid="builder-harness-hrn_codex"]').exists()).toBe(true)
    expect(w.find('[data-testid="builder-harness-hrn_claude"]').exists()).toBe(false)
    await w.get('[data-testid="builder-harness-hrn_codex"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-harness-selected"]').text()).toContain('Claude Code')

    await w.get('[data-testid="builder-harness-search"]').setValue('')
    await flushPromises()
    const rows = w.findAll('[data-testid^="builder-harness-hrn_"]').map((r) => r.text())
    expect(rows[0]).toContain('Claude Code')
    expect(rows.at(-1)).toContain('Gemini CLI')
  })

  it('a non-installed harness toasts its status; a registry one keeps the install line', async () => {
    await signIn()
    mockReads()
    const ui = useUiStore()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Update the README and API docs to match the change')
    await pickChip(w, 'Claude Code')

    await w.get('[data-testid="builder-harness-search"]').setValue('aider')
    await flushPromises()
    await w.get('[data-testid="builder-harness-hrn_aider"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Aider: benchmark missing')

    await w.get('[data-testid="builder-harness-search"]').setValue('codex')
    await flushPromises()
    await w.get('[data-testid="builder-harness-hrn_codex"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Codex CLI: install from the registry first')
  })

  it('check reads the problem chips; ask and write read their who chips', async () => {
    await signIn()
    mockReads()
    const check = await mountModal({ mode: 'agent' })
    await send(check, 'Check every change for security problems')
    expect(check.get('[data-testid="builder-problem-block"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(check.get('[data-testid="builder-problem-ask"]').text()).toBe('Ask the Tech lead')
    expect(check.get('[data-testid="builder-problem-comment"]').text()).toBe('Comment only')

    const ask = await mountModal({ mode: 'agent' })
    await send(ask, 'Ask the designer about empty states')
    expect(ask.get('[data-testid="builder-asks-designer"]').exists()).toBe(true)
    expect(ask.text()).toContain('Who answers')

    const write = await mountModal({ mode: 'agent' })
    await send(write, 'Write the release notes for the merged change')
    expect(write.get('[data-testid="builder-asks-tech-lead"]').exists()).toBe(true)
    expect(write.text()).toContain('Who approves')
  })

  it('access offers read and comment; write waits for do', async () => {
    await signIn()
    mockReads()
    const check = await mountModal({ mode: 'agent' })
    await send(check, 'Check every change for security problems')
    expect(check.get('[data-testid="builder-access-read"]').attributes('aria-pressed')).toBe('true')
    expect(check.get('[data-testid="builder-access-write"]').attributes('disabled')).toBeDefined()

    const doDraft = await mountModal({ mode: 'agent' })
    await send(doDraft, 'Update the README and API docs to match the change')
    await pickChip(doDraft, 'Claude Code')
    expect(doDraft.get('[data-testid="builder-access-write"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(
      doDraft.get('[data-testid="builder-access-write"]').attributes('disabled'),
    ).toBeUndefined()
  })

  it('integrations, skills, memory and the planned learn switch read their states', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Look up how competitors solve this')
    await pickChip(w, 'The web')
    expect(w.get('[data-testid="builder-int-Web"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="builder-int-Figma"]').attributes('aria-pressed')).toBe('false')
    expect(w.get('[data-testid="builder-memory"]').attributes('role')).toBe('switch')
    expect(w.get('[data-testid="builder-memory"]').attributes('aria-checked')).toBe('false')
    expect(w.get('[data-testid="builder-learns"]').attributes('role')).toBe('switch')
    expect(w.get('[data-testid="builder-learns"]').attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('planned')
  })

  it('automations carry the trigger pills with Webhook refused, and the run-as chips', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'automation' })
    await send(w, 'Review new PRs for security problems')
    expect(w.get('[data-testid="builder-trigger-pr-opened"]').exists()).toBe(true)
    expect(w.get('[data-testid="builder-trigger-every-night"]').exists()).toBe(true)
    expect(w.get('[data-testid="builder-trigger-webhook"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-testid="builder-runas-service"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="builder-runas-me"]').text()).toContain('Me · my budget')
    expect(w.get('[data-testid="builder-runas-service"]').text()).toContain(
      'Service account · team budget',
    )
  })
})

describe('BuilderConfigure model edges (T2105)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('with no source on the project it says so, and a check marks no model pressed', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent', projectId: 'prj_none' })
    await send(w, 'Check every change for security problems')
    expect(w.get('[data-testid="builder-models-empty"]').text()).toBe(
      'No model source is connected to this project.',
    )
    expect(w.get('[data-testid="builder-model-default"]').attributes('aria-pressed')).toBe('false')
  })

  it('a check drafted before the reads land takes an allowed model when they do', async () => {
    await signIn()
    mockReads()
    const w = mount(AgentBuilderModal, {
      props: { open: true, mode: 'agent', projectId: 'prj_billing' },
    })
    await w.get('[data-testid="builder-input"]').setValue('Check every change')
    await w.get('[data-testid="builder-send"]').trigger('click')
    await flushPromises()
    expect(
      w
        .get('[data-testid="builder-model-src_anthropic-claude-sonnet-4-6"]')
        .attributes('aria-pressed'),
    ).toBe('true')
  })
})
