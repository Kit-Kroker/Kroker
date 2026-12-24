import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import FactoryHarnessesTab from './FactoryHarnessesTab.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2104 RED: the harnesses tab (v14 §9; FR-HRN-001..003, FR-X-018). The
// lede, the owner-gated install button, the seven-column table over the
// installed and refused rows, the company rules, the registry dialog and
// the install ladder.

const server = useMswServer()

type Harness = components['schemas']['Harness']

const harness = (over: Partial<Harness> & { id: string; name: string }): Harness =>
  ({
    detail: { version: '1.0.0', pinned: false, rule_layers: [] },
    limits_access: true,
    asks_a_person: true,
    session_visible: true,
    counts_cost: true,
    status: 'installed',
    used_by: [],
    benchmark: { adapter: true, verified_case: true },
    ...over,
  }) as Harness

const CLAUDE = harness({
  id: 'hrn_claude',
  name: 'Claude Code',
  detail: { version: '2.1.218', pinned: true, rule_layers: ['native rules', 'hook rules'] },
  used_by: ['agt_1'],
})
const OPENCODE = harness({
  id: 'hrn_opencode',
  name: 'OpenCode',
  detail: { version: '1.18.4', pinned: false, rule_layers: ['native rules'] },
  limits_access: false,
  asks_a_person: false,
  used_by: ['agt_2', 'agt_3', 'agt_4'],
})
const CURSOR = harness({
  id: 'hrn_cursor',
  name: 'Cursor',
  detail: { version: '0.5.1', pinned: false, rule_layers: [] },
  limits_access: false,
  asks_a_person: false,
  counts_cost: false,
  status: 'Refused under strict containment',
})
const CODEX = harness({
  id: 'hrn_codex',
  name: 'Codex CLI',
  detail: { version: '1.0.0', pinned: false, rule_layers: [] },
  status: 'registry',
})
const GEMINI = harness({
  id: 'hrn_gemini',
  name: 'Gemini CLI',
  detail: { version: '0.9.0', pinned: false, rule_layers: [] },
  status: 'registry',
})

const ALL = [CLAUDE, OPENCODE, CURSOR, CODEX, GEMINI]

const RULES =
  'Company rules · Strict containment: a harness that enforces nothing is refused · A judge runs where its model is checked by id (ADR-6) · A new harness runs one benchmark case before any agent can use it · Version drift is reported by sdlc doctor'

const norm = (s: string) => s.replace(/\s+/g, ' ').trim()

async function signIn(
  role: 'owner' | 'tech_lead' = 'owner',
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
          { project: { id: 'prj_billing', name: 'Billing' }, description: 'Billing', role },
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

function mockReads(opts: { items?: Harness[]; fail?: 'error' | 'network' } = {}) {
  server.use(
    http.get('*/api/v1/harnesses', () =>
      opts.fail === 'error'
        ? HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 })
        : opts.fail === 'network'
          ? HttpResponse.error()
          : HttpResponse.json({ items: opts.items ?? ALL, next_cursor: null }),
    ),
  )
}

const mountTab = async (attach = false) => {
  const w = mount(FactoryHarnessesTab, attach ? { attachTo: document.body } : {})
  await flushPromises()
  return w
}

describe('FactoryHarnessesTab (T2104)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the lede reads its sentence; Add harness installs only for a company owner', async () => {
    await signIn('owner')
    mockReads()
    const w = await mountTab()
    expect(w.get('[data-testid="harnesses-lede"]').text()).toBe(
      'Who runs the agent’s loop. Kroker runs it, or a harness does: a coding agent working in the task worktree that Kroker fences, records and pays for. Each harness enforces different things.',
    )
    expect(w.get('[data-testid="add-harness"]').text()).toBe('+ Add harness')
    expect(w.get('[data-testid="add-harness"]').attributes('disabled')).toBeUndefined()

    await signIn('tech_lead')
    mockReads()
    const lead = await mountTab()
    expect(lead.get('[data-testid="add-harness"]').attributes('disabled')).toBeDefined()
    expect(lead.get('[data-testid="add-harness"]').attributes('title')).toBe(
      'Only a company owner installs a harness',
    )

    await signIn('tech_lead', 'agent_session')
    mockReads()
    const agent = await mountTab()
    expect(agent.get('[data-testid="add-harness"]').attributes('disabled')).toBeDefined()
  })

  it('the table keeps its headers exactly and lists the non-registry rows', async () => {
    await signIn('tech_lead')
    mockReads()
    const w = await mountTab()
    expect(w.get('[data-testid="harnesses-table"]').attributes('role')).toBe('table')
    const heads = w.findAll('[data-testid="harnesses-table"] th').map((h) => h.text())
    expect(heads).toEqual([
      'Runs the loop',
      'Limits access',
      'Asks a person',
      'Session visible',
      'Counts cost',
      'Status',
      'Used by',
    ])
    expect(w.find('[data-testid="harness-row-hrn_codex"]').exists()).toBe(false)
    expect(w.find('[data-testid="harness-row-hrn_gemini"]').exists()).toBe(false)
  })

  it('a row reads its name, detail line, four cells, status and used count', async () => {
    await signIn('tech_lead')
    mockReads()
    const w = await mountTab()
    const claude = w.get('[data-testid="harness-row-hrn_claude"]')
    expect(claude.text()).toContain('Claude Code')
    expect(claude.get('[data-testid="harness-detail"]').text()).toBe(
      'Harness · 2.1.218 pinned · native rules + hook rules',
    )
    expect(claude.get('[data-testid="harness-cell-limits"]').text()).toBe('✓')
    expect(claude.get('[data-testid="harness-cell-limits"]').classes()).toContain('is-yes')
    expect(claude.get('[data-testid="harness-cell-limits"]').attributes('aria-label')).toBe(
      'Limits access: yes',
    )
    expect(claude.get('[data-testid="harness-cell-asks"]').attributes('aria-label')).toBe(
      'Asks a person: yes',
    )
    expect(claude.get('[data-testid="harness-status"]').text()).toBe('Ready')
    expect(claude.get('[data-testid="harness-status"]').classes()).toContain('is-ready')
    expect(claude.get('[data-testid="harness-used"]').text()).toBe('1')
    expect(claude.get('[data-testid="harness-used"]').attributes('title')).toBe('agt_1')

    const opencode = w.get('[data-testid="harness-row-hrn_opencode"]')
    expect(opencode.get('[data-testid="harness-cell-limits"]').text()).toBe('✕')
    expect(opencode.get('[data-testid="harness-cell-limits"]').classes()).toContain('is-no')
    expect(opencode.get('[data-testid="harness-cell-asks"]').attributes('aria-label')).toBe(
      'Asks a person: no',
    )
    expect(opencode.get('[data-testid="harness-used"]').text()).toBe('3')
    expect(opencode.get('[data-testid="harness-used"]').attributes('title')).toBe(
      'agt_2, agt_3, agt_4',
    )

    const cursor = w.get('[data-testid="harness-row-hrn_cursor"]')
    expect(cursor.get('[data-testid="harness-detail"]').text()).toBe('Harness · 0.5.1 not pinned')
    expect(cursor.get('[data-testid="harness-status"]').text()).toBe(
      'Refused under strict containment',
    )
    expect(cursor.get('[data-testid="harness-status"]').classes()).toContain('is-refused')
    expect(cursor.get('[data-testid="harness-used"]').text()).toBe('—')
    expect(cursor.get('[data-testid="harness-used"]').attributes('title')).toBeUndefined()
  })

  it('the company rules box and the footnote read their sentences', async () => {
    await signIn('tech_lead')
    mockReads()
    const w = await mountTab()
    expect(norm(w.get('[data-testid="harnesses-rules"]').text())).toBe(RULES)
    expect(w.get('[data-testid="harnesses-footnote"]').text()).toBe(
      'Today harnesses receive provider keys through their environment; the per-run proxy token is planned. Planned: SDK harness, sandbox, A2A.',
    )
  })

  it('loading, a failed read and an empty catalog carry their lines', async () => {
    await signIn('tech_lead')
    mockReads({
      items: [],
    })
    const loading = mount(FactoryHarnessesTab)
    await nextTick()
    expect(loading.get('[data-testid="harnesses-loading"]').exists()).toBe(true)
    await flushPromises()
    expect(loading.find('[data-testid="harnesses-loading"]').exists()).toBe(false)
    expect(loading.get('[data-testid="harnesses-empty"]').text()).toBe(
      'No harnesses are installed.',
    )

    mockReads({ fail: 'error' })
    const failed = await mountTab()
    expect(failed.get('[data-testid="harnesses-error"]').text()).toBe('Could not load harnesses')
    expect(failed.find('[data-testid="harnesses-table"]').exists()).toBe(false)

    mockReads({ fail: 'network' })
    const rejected = await mountTab()
    expect(rejected.get('[data-testid="harnesses-error"]').text()).toBe('Could not load harnesses')
  })

  it('Add harness opens the registry dialog with its rows; without any it reads its empty line', async () => {
    await signIn('owner')
    mockReads()
    const w = await mountTab()
    await w.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    const dialog = w.get('[data-testid="add-harness-dialog"]')
    expect(dialog.text()).toContain('Add a harness')
    expect(w.get('[data-testid="registry-row-hrn_codex"]').text()).toContain('Codex CLI')
    expect(w.get('[data-testid="registry-row-hrn_codex"]').text()).toContain('1.0.0')
    expect(w.get('[data-testid="install-harness-hrn_codex"]').text()).toBe('Install')
    expect(w.get('[data-testid="registry-row-hrn_gemini"]').exists()).toBe(true)
    expect(w.find('[data-testid="registry-row-hrn_claude"]').exists()).toBe(false)

    mockReads({ items: [CLAUDE, OPENCODE] })
    const bare = await mountTab()
    await bare.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    expect(bare.get('[data-testid="registry-empty"]').text()).toBe(
      'Nothing left to install from the registry.',
    )
  })

  it('Escape closes the dialog', async () => {
    await signIn('owner')
    mockReads()
    const w = await mountTab(true)
    await w.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="add-harness-dialog"]').exists()).toBe(true)
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(w.find('[data-testid="add-harness-dialog"]').exists()).toBe(false)
    w.element.remove()
  })

  it('install posts once with a key, replaces the row, toasts and emits changed', async () => {
    await signIn('owner')
    mockReads()
    const posts: Array<{ id: string; key: string | null }> = []
    const installed = harness({
      id: 'hrn_codex',
      name: 'Codex CLI',
      detail: { version: '1.0.0', pinned: false, rule_layers: [] },
      status: 'installed',
      used_by: [],
    })
    server.use(
      http.post('*/api/v1/harnesses/:id/install', async ({ request }) => {
        const id = new URL(request.url).pathname.split('/harnesses/')[1]?.split('/')[0] ?? ''
        posts.push({ id, key: request.headers.get('Idempotency-Key') })
        await new Promise((r) => setTimeout(r, 60))
        return HttpResponse.json(installed)
      }),
    )
    const ui = useUiStore()
    const w = await mountTab()
    await w.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    const button = w.get('[data-testid="install-harness-hrn_codex"]')
    await button.trigger('click')
    expect(w.get('[data-testid="install-harness-hrn_codex"]').text()).toBe('Installing…')
    expect(w.get('[data-testid="install-harness-hrn_codex"]').attributes('disabled')).toBeDefined()
    await button.trigger('click')
    // The mock answers after 60ms.
    await new Promise((r) => setTimeout(r, 150))
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].id).toBe('hrn_codex')
    expect(posts[0].key).toBeTruthy()
    expect(w.get('[data-testid="harness-row-hrn_codex"]').exists()).toBe(true)
    expect(
      w.get('[data-testid="harness-row-hrn_codex"]').get('[data-testid="harness-status"]').text(),
    ).toBe('Ready')
    expect(w.find('[data-testid="registry-row-hrn_codex"]').exists()).toBe(false)
    expect(ui.toasts.at(-1)?.msg).toBe('Codex CLI installed')
    expect(w.emitted('changed')).toHaveLength(1)
  })

  it('a refusal reads the problem detail and keeps the row', async () => {
    await signIn('owner')
    mockReads()
    server.use(
      http.post('*/api/v1/harnesses/:id/install', () =>
        HttpResponse.json(
          { detail: 'the benchmark case never passed', title: 'internal' },
          { status: 500 },
        ),
      ),
    )
    const w = await mountTab()
    await w.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="install-harness-hrn_codex"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="add-harness-error"]').text()).toContain(
      'the benchmark case never passed',
    )
    expect(w.get('[data-testid="registry-row-hrn_codex"]').exists()).toBe(true)
    expect(
      w.get('[data-testid="install-harness-hrn_codex"]').attributes('disabled'),
    ).toBeUndefined()
  })

  it('a network failure reads its own line and keeps the row', async () => {
    await signIn('owner')
    mockReads()
    server.use(http.post('*/api/v1/harnesses/:id/install', () => HttpResponse.error()))
    const w = await mountTab()
    await w.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="install-harness-hrn_codex"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="add-harness-error"]').text()).toBe('Could not install Codex CLI')
    expect(w.get('[data-testid="registry-row-hrn_codex"]').exists()).toBe(true)
  })
})
