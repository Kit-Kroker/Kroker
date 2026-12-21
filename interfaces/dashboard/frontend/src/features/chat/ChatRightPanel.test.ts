import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import ChatRightPanel from './ChatRightPanel.vue'

// T1505 RED: the v14 right panel (v14 §2.2; P:819-858; FR-CHT-001). Props
// keep their names and gain `people: Person[]` (default []). Stable hooks:
// chat-right-panel, chat-panel-run, chat-run-id, chat-run-status,
// chat-run-where, chat-run-tile, chat-run-fact, chat-open-graph,
// chat-no-run, chat-panel-people, chat-add-person-btn, chat-participant,
// chat-person-mark, chat-participant-role, chat-remove-‹person id›,
// chat-add-option-‹person id›, chat-panel-visibility, chat-vis-project,
// chat-vis-participants. There is no pull-to-local block (Planned,
// T1803) and none is asserted.

type Thread = components['schemas']['Thread']
type Run = components['schemas']['Run']
type Person = components['schemas']['Person']
type Principal = components['schemas']['Principal']

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana Reed' }
const KROKER = { id: 'kroker', kind: 'kroker' as const, display_name: 'Kroker' }
const EVE = { id: 'usr_eve_01', kind: 'person' as const, display_name: 'Eve' }

const PEOPLE: Person[] = [
  {
    id: 'usr_ann_01',
    email: 'ann@kroker.dev',
    display_name: 'Ann Martin',
    projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'tech_lead' }],
  },
  {
    id: 'usr_dana_01',
    email: 'dana@kroker.dev',
    display_name: 'Dana Reed',
    projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'developer' }],
  },
]

const participant = (person: Principal, threadId = 'thr_1') => ({ thread_id: threadId, person })

const THREAD: Thread = {
  id: 'thr_1',
  project_id: 'prj_billing_01',
  title: 'Retry Linear webhooks',
  visibility: 'project',
  pinned: false,
  participants: [participant(ANN), participant(DANA), participant(KROKER)],
  run_id: null,
  created_at: '2026-01-15T08:00:00Z',
  last_message_at: '2026-01-15T09:00:00Z',
}

const RUN: Run = {
  id: 'run_cards_01',
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  mode: 'chain',
  source: 'chat',
  outcome: 'running',
  external_reference: null,
  title: 'Rate-limit the public API',
  where: ['plan', 'verify'],
  graph_sha: null,
  graph_name: 'standard',
  started_by: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
  started_at: '2026-01-15T09:00:00Z',
  ended_at: null,
  elapsed_s: 9050,
  cost_usd: 4.12,
  budget_usd: 20,
  needs_me: false,
  waiting_on: null,
  rerun_of: null,
}

const mountPanel = (
  overrides: {
    thread?: Partial<Thread>
    run?: Run | null
    canWriteChat?: boolean
    showAddPerson?: boolean
    availablePeople?: Person[]
    people?: Person[]
  } = {},
) =>
  mount(ChatRightPanel, {
    props: {
      thread: { ...THREAD, ...overrides.thread },
      run: overrides.run === undefined ? RUN : overrides.run,
      canWriteChat: overrides.canWriteChat ?? true,
      showAddPerson: overrides.showAddPerson ?? false,
      availablePeople: overrides.availablePeople ?? [],
      people: overrides.people ?? [],
    },
  })

describe('ChatRightPanel', () => {
  it('without a run the panel holds the invitation and no tiles', () => {
    const w = mountPanel({ run: null })
    expect(w.get('[data-testid="chat-panel-run"]').exists()).toBe(true)
    expect(w.get('[data-testid="chat-no-run"]').text()).toBe(
      'No run yet. Describe the work and Kroker proposes one; you confirm before it starts.',
    )
    expect(w.findAll('[data-testid="chat-run-tile"]')).toHaveLength(0)
    expect(w.find('[data-testid="chat-run-id"]').exists()).toBe(false)
    expect(w.find('[data-testid="chat-open-graph"]').exists()).toBe(false)
    w.unmount()
  })

  it('a run renders its id, a pulsing Running tag, the where line, two tiles and the graph fact', () => {
    const w = mountPanel()
    expect(w.get('[data-testid="chat-run-id"]').text()).toBe('run_cards_01')
    const status = w.get('[data-testid="chat-run-status"]')
    expect(status.classes()).toContain('cmp-status-tag-running')
    expect(status.text()).toBe('Running')
    expect(status.find('.cmp-status-pip').classes()).toContain('is-pulsing')
    expect(w.get('[data-testid="chat-run-where"]').text()).toBe('plan, verify')
    const tiles = w.findAll('[data-testid="chat-run-tile"]')
    expect(tiles).toHaveLength(2)
    expect(tiles[0].text()).toContain('Spend')
    expect(tiles[0].get('[data-testid="stat-value"]').text()).toBe('$4.12')
    expect(tiles[1].text()).toContain('Elapsed')
    expect(tiles[1].get('[data-testid="stat-value"]').text()).toBe('2h 30m')
    const fact = w.get('[data-testid="chat-run-fact"]')
    expect(fact.text()).toContain('graph')
    expect(fact.text()).toContain('standard')
    w.unmount()
  })

  it('spend reads unpriced when the wire carries no cost', () => {
    const w = mountPanel({ run: { ...RUN, cost_usd: null } })
    expect(
      w.findAll('[data-testid="chat-run-tile"]')[0].get('[data-testid="stat-value"]').text(),
    ).toBe('unpriced')
    w.unmount()
  })

  it.each([
    [42, '42s'],
    [90, '1m'],
    [5400, '1h 30m'],
  ])('elapsed %i renders %s', (seconds, text) => {
    const w = mountPanel({ run: { ...RUN, elapsed_s: seconds } })
    expect(
      w.findAll('[data-testid="chat-run-tile"]')[1].get('[data-testid="stat-value"]').text(),
    ).toBe(text)
    w.unmount()
  })

  it('exactly one fact row: graph, or an em dash when the run has none', () => {
    const w = mountPanel()
    const facts = w.findAll('[data-testid="chat-run-fact"]')
    expect(facts).toHaveLength(1)
    expect(facts[0].text()).toContain('graph')
    expect(facts[0].text()).toContain('standard')
    w.unmount()

    const ungraphed = mountPanel({ run: { ...RUN, graph_name: null } })
    expect(ungraphed.findAll('[data-testid="chat-run-fact"]')).toHaveLength(1)
    expect(ungraphed.get('[data-testid="chat-run-fact"]').text()).toContain('—')
    ungraphed.unmount()
  })

  it('Open graph renders for every run and emits open-graph', async () => {
    const w = mountPanel()
    const button = w.get('[data-testid="chat-open-graph"]')
    expect(button.text()).toBe('Open graph →')
    await button.trigger('click')
    expect(w.emitted('open-graph')).toEqual([[]])
    w.unmount()

    const finished = mountPanel({ run: { ...RUN, outcome: 'done' } })
    expect(finished.get('[data-testid="chat-open-graph"]').exists()).toBe(true)
    finished.unmount()
  })

  it('people rows render marks, names, and roles only for listed persons', () => {
    const w = mountPanel({
      people: PEOPLE,
      thread: {
        participants: [participant(ANN), participant(DANA), participant(KROKER), participant(EVE)],
      },
    })
    const rows = w.findAll('[data-testid="chat-participant"]')
    expect(rows).toHaveLength(4)
    // wire order
    expect(rows.map((r) => r.find('[data-testid="chat-person-mark"]').text())).toEqual([
      'AM',
      'DR',
      'K',
      'EV',
    ])
    expect(rows[0].text()).toContain('Ann Martin')
    expect(rows[3].text()).toContain('Eve')
    // roles come from the people list, in this thread's project
    const roles = rows.map((r) =>
      r.find('[data-testid="chat-participant-role"]').exists()
        ? r.find('[data-testid="chat-participant-role"]').text()
        : null,
    )
    expect(roles).toEqual(['tech_lead', 'developer', null, null])
    w.unmount()
  })

  it('without the people list no participant shows a role', () => {
    const w = mountPanel({ people: [] })
    expect(w.findAll('[data-testid="chat-participant-role"]')).toHaveLength(0)
    w.unmount()
  })

  it('Remove renders only for a judge on a multi-person thread and emits the id', async () => {
    const w = mountPanel({ people: PEOPLE })
    const remove = w.get('[data-testid="chat-remove-usr_ann_01"]')
    expect(remove.text()).toBe('Remove')
    await remove.trigger('click')
    expect(w.emitted('remove-participant')).toEqual([['usr_ann_01']])
    expect(w.findAll('[data-testid^="chat-remove-"]')).toHaveLength(3)
    w.unmount()

    const single = mountPanel({
      thread: { participants: [participant(ANN)] },
      people: PEOPLE,
    })
    expect(single.find('[data-testid^="chat-remove-"]').exists()).toBe(false)
    single.unmount()

    const viewer = mountPanel({ people: PEOPLE, canWriteChat: false })
    expect(viewer.find('[data-testid^="chat-remove-"]').exists()).toBe(false)
    viewer.unmount()
  })

  it('+ Add renders for judges only and emits toggle-add-person', async () => {
    const w = mountPanel()
    const add = w.get('[data-testid="chat-add-person-btn"]')
    expect(add.text()).toBe('+ Add')
    await add.trigger('click')
    expect(w.emitted('toggle-add-person')).toEqual([[]])
    w.unmount()

    const viewer = mountPanel({ canWriteChat: false })
    expect(viewer.find('[data-testid="chat-add-person-btn"]').exists()).toBe(false)
    viewer.unmount()
  })

  it('add options render when the pane is opened and emit the person id', async () => {
    const w = mountPanel({ showAddPerson: true, availablePeople: [EVE] })
    const option = w.get('[data-testid="chat-add-option-usr_eve_01"]')
    expect(option.text()).toBe('+ Eve')
    await option.trigger('click')
    expect(w.emitted('add-participant')).toEqual([['usr_eve_01']])
    w.unmount()

    const closed = mountPanel({ availablePeople: [EVE] })
    expect(closed.find('[data-testid="chat-add-option-usr_eve_01"]').exists()).toBe(false)
    closed.unmount()
  })

  it('the visibility control: labels, active state, payloads', async () => {
    const w = mountPanel()
    expect(w.get('[data-testid="chat-vis-project"]').text()).toBe('Project')
    expect(w.get('[data-testid="chat-vis-participants"]').text()).toBe('Only people here')
    expect(w.get('[data-testid="chat-vis-project"]').classes()).toContain('is-active')
    expect(w.get('[data-testid="chat-vis-participants"]').classes()).not.toContain('is-active')

    await w.get('[data-testid="chat-vis-participants"]').trigger('click')
    expect(w.emitted('set-visibility')).toEqual([['participants_only']])
    await w.get('[data-testid="chat-vis-project"]').trigger('click')
    expect(w.emitted('set-visibility')?.[1]).toEqual(['project'])
    w.unmount()
  })

  it('both visibility buttons disable for a non-judging principal', () => {
    const w = mountPanel({ canWriteChat: false })
    expect((w.get('[data-testid="chat-vis-project"]').element as HTMLButtonElement).disabled).toBe(
      true,
    )
    expect(
      (w.get('[data-testid="chat-vis-participants"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    w.unmount()
  })
})
