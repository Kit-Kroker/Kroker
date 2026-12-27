import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import AgentBuilderModal from './AgentBuilderModal.vue'

// T2105 RED: the builder chat (v14 §10.3). The intro per mode, the template
// chips, the drafted reply with its bullets, the one question per kind, the
// next-step chips, and the free-text edits afterwards.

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

const HARNESS_NAMES = ['Claude Code', 'OpenCode']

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

function mockReads(opts: { devModel?: string } = {}) {
  server.use(
    http.get('*/api/v1/agents', () => HttpResponse.json({ items: AGENTS, next_cursor: null })),
    http.get('*/api/v1/agents/:id/config', ({ request }) => {
      const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0]
      return HttpResponse.json({
        agent: id,
        fields:
          id === 'def_dev'
            ? [{ name: 'model', value: opts.devModel ?? 'glm-5.3', source: 'project' }]
            : [],
        rules: [],
        what_will_run: [],
      })
    }),
    http.get('*/api/v1/harnesses', () =>
      HttpResponse.json({
        items: HARNESS_NAMES.map((name, i) => ({
          id: `hrn_${i}`,
          name,
          detail: { version: '1.0.0', pinned: false, rule_layers: [] },
          limits_access: true,
          asks_a_person: false,
          session_visible: true,
          counts_cost: true,
          status: 'installed',
          used_by: [],
          benchmark: { adapter: true, verified_case: true },
        })),
        next_cursor: null,
      }),
    ),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({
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

const valueOf = (w: ReturnType<typeof mount>, testid: string) =>
  (w.get(`[data-testid="${testid}"]`).element as HTMLInputElement).value

describe('BuilderChat (T2105)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the three intros read their sentences; the step intro names the kinds', async () => {
    await signIn()
    mockReads()
    const step = await mountModal({ mode: 'step', stage: 'build', after: 'Code' })
    expect(step.get('[data-testid="builder-chat"]').text()).toContain(
      'Adding a step to Build, after Code. Here a step can do or check. Describe what it should do, or pick one of these.',
    )
    const agent = await mountModal({ mode: 'agent' })
    expect(agent.get('[data-testid="builder-chat"]').text()).toContain(
      'Describe the agent you want, or start from a template.',
    )
    const automation = await mountModal({ mode: 'automation' })
    expect(automation.get('[data-testid="builder-chat"]').text()).toContain(
      'Let’s set up an automation. Describe what should happen and when, or start from a template.',
    )
  })

  it('the template chips offer the mode templates and draft on click', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'step', stage: 'understand', after: 'Intake' })
    const labels = w.findAll('[data-testid="builder-chip"]').map((c) => c.text())
    expect(labels).toEqual(['Ask the designer about UI states', 'Competitor scan'])
    await pickChip(w, 'Ask the designer about UI states')
    expect(valueOf(w, 'builder-name')).toBe('ask-the-designer')
    expect(
      w
        .findAll('[data-testid="builder-msg"]')
        .map((m) => m.classes().find((c) => c.startsWith('is-'))),
    ).toEqual(['is-kroker', 'is-person', 'is-kroker'])
  })

  it('a first description drafts with the io line, the bullets and the check question', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Check every change for security problems')

    const kroker = w.findAll('[data-testid="builder-msg"].is-kroker').at(-1)!
    expect(kroker.text()).toContain(
      'Drafted security-check, a Check agent: work → pass or fail with findings.',
    )
    expect(kroker.text()).toContain('glm-5.3')
    expect(kroker.text()).toContain('claude-sonnet-4-6')
    expect(valueOf(w, 'builder-name')).toBe('security-check')

    const chips = w.findAll('[data-testid="builder-chip"]').map((c) => c.text())
    expect(chips).toEqual([
      'Block and send back to Code',
      'Ask the Tech lead',
      'Only comment on the PR',
    ])

    await pickChip(w, 'Block and send back to Code')
    expect(w.findAll('[data-testid="builder-chip"]').map((c) => c.text())).toEqual([
      'Try it on the last 5 runs',
      'Add the skill sql-safety',
      'That’s it',
    ])
    expect(w.findAll('[data-testid="builder-msg"].is-kroker').at(-1)!.text()).toContain('Done.')
    expect(
      w
        .findAll('[data-testid="builder-chip"]')
        .some((c) => c.text() === 'Block and send back to Code'),
    ).toBe(false)
  })

  it('each kind asks its own question; the answers apply to the draft', async () => {
    await signIn()
    mockReads()
    const research = await mountModal({ mode: 'agent' })
    await send(research, 'Look up how competitors solve this')
    expect(research.findAll('[data-testid="builder-chip"]').map((c) => c.text())).toEqual([
      'The web',
      'Web + Linear and Sentry history',
    ])
    await pickChip(research, 'Web + Linear and Sentry history')
    await research.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()
    expect(research.get('[data-testid="builder-int-Linear"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(research.get('[data-testid="builder-int-Sentry"]').attributes('aria-pressed')).toBe(
      'true',
    )

    const ask = await mountModal({ mode: 'agent' })
    await send(ask, 'Ask the designer about empty states')
    expect(ask.findAll('[data-testid="builder-chip"]').map((c) => c.text())).toEqual([
      'Product owner',
      'Designer',
      'Tech lead',
    ])
    await pickChip(ask, 'Designer')
    expect(ask.get('[data-testid="builder-asks-designer"]').attributes('aria-pressed')).toBe('true')

    const write = await mountModal({ mode: 'agent' })
    await send(write, 'Write the release notes for the merged change')
    expect(write.findAll('[data-testid="builder-chip"]').map((c) => c.text())).toEqual([
      'Nobody, just attach it',
      'Tech lead',
      'Product owner',
    ])
    await pickChip(write, 'Tech lead')
    expect(write.get('[data-testid="builder-asks-tech-lead"]').attributes('aria-pressed')).toBe(
      'true',
    )
  })

  it('a do draft asks for a harness; picking one names it in the configure panel', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Update the README and API docs to match the change')
    const chips = w.findAll('[data-testid="builder-chip"]').map((c) => c.text())
    expect(chips).toEqual(['Claude Code', 'OpenCode', 'Browse all harnesses'])
    await pickChip(w, 'Claude Code')
    await w.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-harness-selected"]').text()).toContain('Claude Code')
  })

  it('an automation drafts, asks for the trigger with six options, then its own question', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'automation' })
    await send(w, 'Review new PRs for security problems')
    expect(w.findAll('[data-testid="builder-chip"]').map((c) => c.text())).toEqual([
      'PR opened',
      'Linear label',
      'Slack mention',
      'Sentry issue',
      'Every Monday',
      'Every night',
    ])
    await pickChip(w, 'Every Monday')
    const chips = w.findAll('[data-testid="builder-chip"]').map((c) => c.text())
    expect(chips).toEqual([
      'Only comment on the PR',
      'Request changes on the PR',
      'Ask the Tech lead',
    ])
    await pickChip(w, 'Request changes on the PR')
    await w.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-problem-block"]').attributes('aria-pressed')).toBe('true')
  })

  it('the next-step chips: the test tab, the suggested skill and the ready line', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Check every change for security problems')
    await pickChip(w, 'Ask the Tech lead')

    await pickChip(w, 'Try it on the last 5 runs')
    expect(w.get('[data-testid="builder-tab-test"]').attributes('aria-selected')).toBe('true')
    await w.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()

    await pickChip(w, 'Add the skill sql-safety')
    expect(w.get('[data-testid="builder-skill-sql-safety"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(
      w
        .findAll('[data-testid="builder-chip"]')
        .some((c) => c.text() === 'Add the skill sql-safety'),
    ).toBe(false)

    await pickChip(w, 'That’s it')
    expect(w.findAll('[data-testid="builder-msg"]').at(-1)!.text()).toContain(
      'Ready. It starts in shadow: it watches runs and decides nothing until you make it live.',
    )
  })

  it('a check that already carries sql-safety is offered repo-conventions', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Check every change for security problems')
    await w.get('[data-testid="builder-skill-sql-safety"]').trigger('click')
    await pickChip(w, 'Block and send back to Code')
    const chips = w.findAll('[data-testid="builder-chip"]').map((c) => c.text())
    expect(chips).toContain('Add the skill repo-conventions')
    expect(chips).not.toContain('Add the skill sql-safety')
  })

  it('use <word> picks the first connected model; the dev family is refused for checks', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Check every change for security problems')
    await pickChip(w, 'Only comment on the PR')
    await send(w, 'use opus')
    expect(w.findAll('[data-testid="builder-msg"]').at(-1)!.text()).toContain('claude-opus-5')
    await w.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()
    expect(
      w.get('[data-testid="builder-model-src_anthropic-claude-opus-5"]').attributes('aria-pressed'),
    ).toBe('true')

    await send(w, 'use glm')
    const reply = w.findAll('[data-testid="builder-msg"]').at(-1)!.text()
    expect(reply).toContain('glm')
    expect(reply).toContain('ADR-6')
    expect(
      w.get('[data-testid="builder-model-src_anthropic-claude-opus-5"]').attributes('aria-pressed'),
    ).toBe('true')

    await send(w, 'use granite')
    expect(w.findAll('[data-testid="builder-msg"]').at(-1)!.text()).toBe(
      'No connected model matches granite.',
    )
  })

  it('the remaining free texts: integrations, remembering, and instruction appends', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    await send(w, 'Look up how competitors solve this')
    await pickChip(w, 'The web')

    await send(w, 'also read Sentry')
    await w.get('[data-testid="builder-tab-configure"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-int-Sentry"]').attributes('aria-pressed')).toBe('true')

    await send(w, 'remember what it learns')
    expect(w.findAll('[data-testid="builder-msg"]').at(-1)!.text()).toContain('planned')
    expect(w.get('[data-testid="builder-learns"]').attributes('disabled')).toBeDefined()

    await send(w, 'Also compare against the last release')
    expect(w.findAll('[data-testid="builder-msg"]').at(-1)!.text()).toBe(
      'Added that to its instructions.',
    )
    expect(valueOf(w, 'builder-instructions')).toContain('Also compare against the last release')
  })

  it('Enter sends, Shift+Enter does not', async () => {
    await signIn()
    mockReads()
    const w = await mountModal({ mode: 'agent' })
    const input = w.get('[data-testid="builder-input"]')
    await input.setValue('Check the changes')
    await input.trigger('keydown', { key: 'Enter', shiftKey: true })
    await flushPromises()
    expect(w.findAll('[data-testid="builder-msg"].is-person')).toHaveLength(0)
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(w.findAll('[data-testid="builder-msg"].is-person')).toHaveLength(1)
    expect(w.get('[data-testid="builder-send"]').attributes('aria-label')).toBe('Send')
  })
})
