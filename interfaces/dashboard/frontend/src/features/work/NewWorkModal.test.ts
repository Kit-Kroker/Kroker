import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import NewWorkModal from './NewWorkModal.vue'

// T1703 RED: the New work item modal on the DS Modal (v14 §4.2; AS-WRK-01/02;
// FR-WRK-010/011/013; P:2421-2493). The dialog is the DS Modal in size lg; the
// chain form offers five run cards, a spending limit and the gates block in
// its empty state; the submit sends no gate_overrides.

const server = useMswServer()

type ProjectEntry = {
  project: { id: string; name: string; colour: string }
  description: string
  role: string
}

const BILLING: ProjectEntry = {
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  description: 'Billing',
  role: 'tech_lead',
}
const SEARCH: ProjectEntry = {
  project: { id: 'prj_search_01', name: 'Search', colour: 'accent' },
  description: 'Search',
  role: 'developer',
}

function setupStores(
  projects: ProjectEntry[] = [BILLING],
  selectedProjectId: string | null = 'prj_billing_01',
) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    projects,
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  auth.selectedProjectId = selectedProjectId
  const ui = useUiStore()
  return { pinia, ui }
}

function runOk(pipeline: string) {
  return HttpResponse.json({
    id: 'run_new_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'chain',
    source: 'console',
    outcome: 'queued',
    external_reference: null,
    title: 'Add tax invoice PDF',
    where: ['research'],
    graph_sha: null,
    graph_name: pipeline,
    started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 0,
    cost_usd: null,
    budget_usd: 10,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    goal: 'Add tax invoice PDF',
    pipeline,
    gate_overrides: [],
    nodes: [],
  })
}

describe('NewWorkModal', () => {
  it('the dialog is the DS Modal: role dialog on the hook root, labelled, with the form', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    const root = wrapper.get('[data-testid="new-work-modal"]')
    expect(root.attributes('role')).toBe('dialog')
    expect(root.attributes('aria-modal')).toBe('true')
    const labelledby = root.attributes('aria-labelledby')
    expect(labelledby).toBeTruthy()
    expect(wrapper.get(`#${labelledby}`).text()).toBe('New work item')
    expect(wrapper.get('[data-testid="new-work-form"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('the goal carries the spec label and placeholder', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    expect(wrapper.get('[data-testid="new-work-goal-label"]').text()).toBe(
      'What should the factory build?',
    )
    const goal = wrapper.get('[data-testid="new-work-goal"]')
    expect(goal.attributes('id')).toBe('new-work-goal')
    expect(goal.attributes('placeholder')).toBe('Describe the work to queue it.')
    wrapper.unmount()
  })

  it('the five run cards sit in order with labels, graph subs and aria-pressed', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    const expected: Array<[string, string, string, boolean]> = [
      ['new-work-mode-triage', 'Let Kroker pick', 'triage', true],
      ['new-work-mode-default', 'Standard', 'default', false],
      ['new-work-mode-default-research', 'Research first', 'default-research', false],
      ['new-work-mode-seeded', 'Code only', 'seeded', false],
      ['new-work-mode-swarm', 'Swarm', 'swarm', false],
    ]
    const cards = wrapper.findAll('[data-testid^="new-work-mode-"]')
    expect(cards.map((card) => card.attributes('data-testid'))).toEqual(
      expected.map(([hook]) => hook),
    )
    for (const [hook, label, sub, pressed] of expected) {
      const card = wrapper.get(`[data-testid="${hook}"]`)
      expect(card.attributes('aria-pressed'), `${hook} aria-pressed`).toBe(String(pressed))
      expect(card.get(`[data-testid="new-work-choice-${sub}-label"]`).text()).toBe(label)
      expect(card.get(`[data-testid="new-work-choice-${sub}-sub"]`).text()).toBe(sub)
    }
    wrapper.unmount()
  })

  it('the spending group reads three pressed buttons, No limit pressed', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    const expected: Array<[string, string, boolean]> = [
      ['new-work-budget-none', 'No limit', true],
      ['new-work-budget-10', '$10', false],
      ['new-work-budget-20', '$20', false],
    ]
    for (const [hook, label, pressed] of expected) {
      const button = wrapper.get(`[data-testid="${hook}"]`)
      expect(button.text()).toBe(label)
      expect(button.attributes('aria-pressed')).toBe(String(pressed))
    }
    wrapper.unmount()
  })

  it('the footer note reads the prompt while the goal is blank and the promise after typing', async () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    expect(wrapper.get('[data-testid="new-work-foot-note"]').text()).toBe(
      'Describe the work to queue it.',
    )
    await wrapper.get('[data-testid="new-work-goal"]').setValue('Add tax invoice PDF')
    expect(wrapper.get('[data-testid="new-work-foot-note"]').text()).toBe(
      'You will see it in Work right away.',
    )
    wrapper.unmount()
  })

  it('validates blank goal without calling POST /runs and stays open (AS-WRK-02)', async () => {
    let posted = 0
    server.use(
      http.post('*/api/v1/runs', () => {
        posted += 1
        return HttpResponse.json({}, { status: 500 })
      }),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '   ' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.find('form').trigger('submit')
    expect(wrapper.get('[data-testid="new-work-goal-error"]').text()).toBe(
      'Describe the work to queue it.',
    )
    expect(posted).toBe(0)
    expect(ui.newWorkOpen).toBe(true)
    // the submit button is never disabled for an empty goal
    expect(
      (wrapper.get('[data-testid="new-work-submit"]').element as HTMLButtonElement).disabled,
    ).toBe(false)
  })

  it('typing a goal clears the field error and flips the footer note', async () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.find('form').trigger('submit')
    expect(wrapper.get('[data-testid="new-work-goal-error"]').text()).toBe(
      'Describe the work to queue it.',
    )

    // the sentence yields as soon as the person answers it
    await wrapper.get('[data-testid="new-work-goal"]').setValue('Add tax invoice PDF')
    expect(wrapper.find('[data-testid="new-work-goal-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="new-work-foot-note"]').text()).toBe(
      'You will see it in Work right away.',
    )
    wrapper.unmount()
  })

  it('a chain submit sends no gate_overrides and null budget under No limit (AS-WRK-01)', async () => {
    let bodySeen: Record<string, unknown> | null = null
    let idempotencyKey: string | null = null
    server.use(
      http.post('*/api/v1/runs', async ({ request }) => {
        bodySeen = (await request.json()) as Record<string, unknown>
        idempotencyKey = request.headers.get('Idempotency-Key')
        return runOk('default-research')
      }),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '  Add tax invoice PDF  ' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('[data-testid="new-work-mode-default-research"]').trigger('click')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(bodySeen).toMatchObject({
      project: 'prj_billing_01',
      mode: 'chain',
      goal: 'Add tax invoice PDF',
      source: 'console',
      pipeline: 'default-research',
      budget_usd: null,
    })
    expect('gate_overrides' in bodySeen, 'no gate_overrides key at all').toBe(false)
    expect(idempotencyKey, 'the request stays idempotent').toBeTruthy()
    expect(ui.newWorkOpen).toBe(false)
    expect(wrapper.emitted('created')).toHaveLength(1)
  })

  it('a $10 limit rides along in the same body', async () => {
    let bodySeen: Record<string, unknown> | null = null
    server.use(
      http.post('*/api/v1/runs', async ({ request }) => {
        bodySeen = (await request.json()) as Record<string, unknown>
        return runOk('default-research')
      }),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('[data-testid="new-work-mode-default-research"]').trigger('click')
    await wrapper.get('[data-testid="new-work-budget-10"]').trigger('click')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(bodySeen).toMatchObject({ pipeline: 'default-research', budget_usd: 10 })
    expect(ui.newWorkOpen).toBe(false)
  })

  it('the gates block shows its heading and its one empty-state line, and no tile', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    const gates = wrapper.get('[data-testid="new-work-gates"]')
    expect(wrapper.get('[data-testid="new-work-gates-title"]').text()).toBe(
      'Where it stops for people',
    )
    expect(wrapper.get('[data-testid="new-work-gates-empty"]').text()).toBe(
      'The gate settings for this pipeline are not available here.',
    )
    expect(gates.findAll('select'), 'no tile').toHaveLength(0)
    expect(gates.find('[data-testid^="gate-policy-"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('a failed chain submit shows the problem detail inline', async () => {
    server.use(
      http.post('*/api/v1/runs', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Internal', status: 500, detail: 'The graph is broken.' },
          { status: 500 },
        ),
      ),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="new-work-submit-error"]').text()).toBe('The graph is broken.')
    expect(ui.newWorkOpen).toBe(true)
  })

  it('Cancel closes the dialog', async () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    await wrapper.get('[data-testid="new-work-cancel"]').trigger('click')
    expect(ui.newWorkOpen).toBe(false)
    wrapper.unmount()
  })

  it('the Escape key closes the dialog', async () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, {
      attachTo: document.body,
      global: { plugins: [pinia] },
    })
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(ui.newWorkOpen).toBe(false)
    wrapper.unmount()
  })

  it('the goal textarea is the active element after open', async () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, {
      attachTo: document.body,
      global: { plugins: [pinia] },
    })
    await flushPromises()
    expect(document.activeElement).toBe(wrapper.get('[data-testid="new-work-goal"]').element)
    wrapper.unmount()
  })

  it('the Project select appears for two unselected projects, not for one; none reads the error', async () => {
    // two projects and none selected: the select lists both names
    const both = setupStores([BILLING, SEARCH], null)
    both.ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    const bothWrap = mount(NewWorkModal, { global: { plugins: [both.pinia] } })
    const options = bothWrap.get('[data-testid="new-work-project"]').findAll('option')
    expect(options.map((option) => option.text())).toEqual(['Billing', 'Search'])
    bothWrap.unmount()

    // one project: it is used without a control
    const one = setupStores([BILLING], null)
    one.ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    const oneWrap = mount(NewWorkModal, { global: { plugins: [one.pinia] } })
    expect(oneWrap.find('[data-testid="new-work-project"]').exists()).toBe(false)
    oneWrap.unmount()

    // no project at all: Queue run shows the submit error
    server.use(
      http.post('*/api/v1/runs', () => {
        return HttpResponse.json({}, { status: 500 })
      }),
    )
    const none = setupStores([], null)
    none.ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    const noneWrap = mount(NewWorkModal, { global: { plugins: [none.pinia] } })
    await noneWrap.find('form').trigger('submit')
    await flushPromises()
    expect(noneWrap.get('[data-testid="new-work-submit-error"]').text()).toBe('Select a project.')
    noneWrap.unmount()
  })

  it('an opening goal is prefilled', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: 'Ship the billing export' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    expect(
      (wrapper.get('[data-testid="new-work-goal"]').element as HTMLTextAreaElement).value,
    ).toBe('Ship the billing export')
    wrapper.unmount()
  })

  it('opened on Swarm the form starts with one empty criterion', () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    const rows = wrapper.findAll('[data-testid^="swarm-row-"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].attributes('data-testid')).toBe('swarm-row-1')
    expect(
      (wrapper.get('[data-testid="swarm-criterion-1"]').element as HTMLInputElement).value,
    ).toBe('')
    expect(wrapper.get('[data-testid="swarm-criteria-note"]').text()).toBe(
      'The swarm is done when Kroker or a person verifies every one. Agents only say "done".',
    )
    wrapper.unmount()
  })

  it('Start swarm with only the empty row shows the sentence and sends nothing', async () => {
    let posted = 0
    server.use(
      http.post('*/api/v1/runs', () => {
        posted += 1
        return HttpResponse.json({}, { status: 500 })
      }),
    )
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: 'Refactor auth middleware' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.find('form').trigger('submit')
    expect(wrapper.get('[data-testid="new-work-submit-error"]').text()).toBe(
      'Add at least one acceptance criterion.',
    )
    expect(posted, 'nothing is sent').toBe(0)
    expect(ui.newWorkOpen).toBe(true)
    wrapper.unmount()
  })

  it('a typed criterion sends the swarm body of the contract, at the new defaults', async () => {
    let bodySeen: Record<string, unknown> | null = null
    let idempotencyKey: string | null = null
    server.use(
      http.post('*/api/v1/runs', async ({ request }) => {
        bodySeen = (await request.json()) as Record<string, unknown>
        idempotencyKey = request.headers.get('Idempotency-Key')
        return runSwarmOk()
      }),
    )
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: '  Refactor auth middleware  ' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('[data-testid="swarm-criterion-1"]').setValue('  Every test passes  ')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(bodySeen).toMatchObject({
      project: 'prj_billing_01',
      mode: 'swarm',
      goal: 'Refactor auth middleware',
      source: 'console',
      criteria: ['Every test passes'],
      roster: { template: 'standard' },
      bounds: { budget_usd: 40, max_claims: 30, wall_clock_h: 4 },
      join: 'internal_only',
    })
    expect(Object.keys(bodySeen).sort()).toEqual([
      'bounds',
      'criteria',
      'goal',
      'join',
      'mode',
      'project',
      'roster',
      'source',
    ])
    expect(idempotencyKey, 'the request stays idempotent').toBeTruthy()
    expect(ui.newWorkOpen).toBe(false)
    expect(wrapper.emitted('created')).toHaveLength(1)
  })

  it('picking Lean, $20, 60 and 8h and the other join rides along in the same body', async () => {
    let bodySeen: Record<string, unknown> | null = null
    server.use(
      http.post('*/api/v1/runs', async ({ request }) => {
        bodySeen = (await request.json()) as Record<string, unknown>
        return runSwarmOk()
      }),
    )
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: 'Refactor auth middleware' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('[data-testid="swarm-roster-lean"]').trigger('click')
    await wrapper.get('[data-testid="swarm-budget-20"]').trigger('click')
    await wrapper.get('[data-testid="swarm-claims-60"]').trigger('click')
    await wrapper.get('[data-testid="swarm-wall-clock-8"]').trigger('click')
    await wrapper.get('[data-testid="swarm-join-also_connected_agents"]').trigger('click')
    await wrapper.get('[data-testid="swarm-criterion-1"]').setValue('Family check passes')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(bodySeen).toMatchObject({
      mode: 'swarm',
      criteria: ['Family check passes'],
      roster: { template: 'lean' },
      bounds: { budget_usd: 20, max_claims: 60, wall_clock_h: 8 },
      join: 'also_connected_agents',
    })
  })

  it('Swarm hides the chain options, sits 40px from the top, and Code only restores it', async () => {
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'chain', goal: '' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })
    expect(wrapper.get('[data-testid="new-work-budget"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="new-work-submit"]').text()).toBe('Queue run')

    await wrapper.get('[data-testid="new-work-mode-swarm"]').trigger('click')
    expect(wrapper.find('[data-testid="new-work-budget"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="new-work-gates"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="new-work-submit"]').text()).toBe('Start swarm')
    // the taller form sits 40px below the window's top (P:5215)
    const backdrop = wrapper.get('[data-testid="modal-backdrop"]')
    expect((backdrop.element as HTMLElement).style.paddingTop).toBe('40px')

    await wrapper.get('[data-testid="new-work-mode-seeded"]').trigger('click')
    expect(wrapper.get('[data-testid="new-work-budget"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="new-work-submit"]').text()).toBe('Queue run')
    expect((backdrop.element as HTMLElement).style.paddingTop).toBe('')
    wrapper.unmount()
  })

  it('the created event carries the swarm run', async () => {
    server.use(http.post('*/api/v1/runs', () => runSwarmOk()))
    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: 'Refactor auth middleware' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    await wrapper.get('[data-testid="swarm-criterion-1"]').setValue('Every test passes')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    const emitted = wrapper.emitted('created') ?? []
    expect(emitted).toHaveLength(1)
    const run = emitted[0][0] as { id: string; mode: string }
    expect(run.id).toBe('swm_new_01')
    expect(run.mode).toBe('swarm')
    wrapper.unmount()
  })

  it('submits a swarm run and surfaces a 422 roster problem inline', async () => {
    server.use(
      http.post('*/api/v1/runs', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Unprocessable',
            status: 422,
            code: 'roster_family_uncovered',
            detail: 'No agent covers family qa.',
          },
          { status: 422 },
        ),
      ),
    )

    const { pinia, ui } = setupStores()
    ui.openNewWork({ mode: 'swarm', goal: 'Refactor auth middleware' })
    const wrapper = mount(NewWorkModal, { global: { plugins: [pinia] } })

    expect(wrapper.get('[data-testid="new-work-submit"]').text()).toBe('Start swarm')
    await wrapper.get('[data-testid="swarm-criterion-1"]').setValue('Family check passes')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[data-testid="new-work-submit-error"]').text()).toContain(
      'No agent covers family qa.',
    )
  })
})

// a swarm-shaped POST /runs response for the created event
function runSwarmOk(): HttpResponse {
  return HttpResponse.json({
    id: 'swm_new_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'swarm',
    source: 'console',
    outcome: 'running',
    external_reference: null,
    title: 'Refactor auth middleware',
    where: ['build'],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 0,
    cost_usd: null,
    budget_usd: 40,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    criteria: ['Every test passes'],
    roster: { template: 'standard' },
    bounds: { budget_usd: 40, max_claims: 30, wall_clock_h: 4 },
    join: 'internal_only',
    agents: [],
  })
}
