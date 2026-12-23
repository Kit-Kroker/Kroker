import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/data-plane/schema'
import TaskBoard from './TaskBoard.vue'

// T2002 RED: the read-only task board (v14 §5.5; FR-SWM-036; FR-X-018;
// P:1410-1424). Five columns, agents write the first three, Kroker the last
// two — and not one button anywhere.

type Task = components['schemas']['Task']

const task = (over: Partial<Task> & { id: string }): Task =>
  ({
    title: `Do ${over.id}`,
    status: 'open',
    claim: null,
    diverged: false,
    ...over,
  }) as Task

const claimed = (id: string, claimer = 'ses_01'): Task =>
  task({
    id,
    status: 'claimed',
    claim: {
      id: `clm_${id}`,
      claimer,
      fencing_value: 1,
      lease_expires_at: '2026-01-15T14:30:00Z',
      released_at: null,
    },
  })

const FIVE = [
  task({ id: 'T-01' }),
  claimed('T-02'),
  task({ id: 'T-03', status: 'evidence_posted' }),
  task({ id: 'T-04', status: 'verified', diverged: true }),
  task({ id: 'T-05', status: 'rejected' }),
]

describe('TaskBoard', () => {
  it('the heading and the read-only line', () => {
    const w = mount(TaskBoard, {
      props: { tasks: FIVE, loading: false, error: null, recorded: false },
    })
    const board = w.get('[data-testid="swarm-board"]')
    expect(board.text()).toContain('Task board')
    expect(board.text()).toContain(
      'agents claim tasks with a lease; only Kroker moves a task to Verified or Rejected',
    )
    // READ-ONLY: not one button
    expect(w.findAll('button')).toHaveLength(0)
  })

  it('five columns in the contract order with labels, counts and zones', () => {
    const w = mount(TaskBoard, {
      props: { tasks: FIVE, loading: false, error: null, recorded: false },
    })
    const cols = w
      .findAll('[data-testid^="swarm-col-"]')
      .filter((c) => /^swarm-col-\w+$/.test(c.attributes('data-testid') ?? ''))
    expect(cols.map((c) => c.attributes('data-testid'))).toEqual([
      'swarm-col-open',
      'swarm-col-claimed',
      'swarm-col-evidence_posted',
      'swarm-col-verified',
      'swarm-col-rejected',
    ])
    expect(cols[0].text()).toContain('Open')
    expect(cols[2].text()).toContain('Evidence posted')
    expect(cols[3].text()).toContain('Verified by Kroker')
    expect(cols[4].text()).toContain('Rejected by Kroker')
    for (const i of [0, 1, 2, 3, 4]) {
      expect(
        cols[i]
          .get(
            `[data-testid="swarm-col-count-${['open', 'claimed', 'evidence_posted', 'verified', 'rejected'][i]}"]`,
          )
          .text(),
      ).toBe('1')
    }
    expect(w.get('[data-testid="swarm-col-zone-open"]').text()).toBe('agents write')
    expect(w.get('[data-testid="swarm-col-zone-claimed"]').text()).toBe('agents write')
    expect(w.get('[data-testid="swarm-col-zone-evidence_posted"]').text()).toBe('agents write')
    expect(w.get('[data-testid="swarm-col-zone-verified"]').text()).toBe('Kroker writes')
    expect(w.get('[data-testid="swarm-col-zone-rejected"]').text()).toBe('Kroker writes')
  })

  it('a card reads id, title, claimant, lease, evidence, note and divergence', () => {
    const w = mount(TaskBoard, {
      props: { tasks: FIVE, loading: false, error: null, recorded: false },
    })
    const claimed = w.get('[data-testid="swarm-task-T-02"]')
    expect(claimed.text()).toContain('T-02')
    expect(claimed.text()).toContain('Do T-02')
    expect(claimed.text()).toContain('ses_01')
    expect(claimed.get('[data-testid="task-lease"]').text()).toContain('lease until')
    const verified = w.get('[data-testid="swarm-task-T-04"]')
    expect(verified.get('[data-testid="task-evidence"]').text()).toBe('↳ evidence: not recorded')
    const note = verified.get('[data-testid="task-note"]')
    expect(note.text()).toBe('Kroker note: not recorded')
    expect(note.attributes('data-tone')).toBe('done')
    expect(verified.get('[data-testid="task-diverged"]').text()).toBe(
      'authoritative status differs',
    )
    const rejected = w.get('[data-testid="swarm-task-T-05"]')
    expect(rejected.get('[data-testid="task-note"]').attributes('data-tone')).toBe('failed')
    // a claimed card carries no evidence line
    expect(claimed.find('[data-testid="task-evidence"]').exists()).toBe(false)
  })

  it('an empty column shows its dash', () => {
    const w = mount(TaskBoard, {
      props: { tasks: [task({ id: 'T-01' })], loading: false, error: null, recorded: false },
    })
    const rejected = w.get('[data-testid="swarm-col-rejected"]')
    expect(rejected.get('[data-testid="swarm-col-count-rejected"]').text()).toBe('0')
    expect(rejected.text()).toContain('—')
    expect(w.find('[data-testid="swarm-task-T-02"]').exists()).toBe(false)
  })

  it('loading and error replace the columns; recorded names the snapshot', () => {
    const loading = mount(TaskBoard, {
      props: { tasks: [], loading: true, error: null, recorded: false },
    })
    expect(loading.text()).toContain('Loading board tasks…')
    expect(loading.find('[data-testid^="swarm-col-"]').exists()).toBe(false)
    loading.unmount()

    const failed = mount(TaskBoard, {
      props: {
        tasks: [],
        loading: false,
        error: 'The board could not be loaded.',
        recorded: false,
      },
    })
    expect(failed.text()).toContain('The board could not be loaded.')
    expect(failed.find('[data-testid^="swarm-col-"]').exists()).toBe(false)
    failed.unmount()

    const recorded = mount(TaskBoard, {
      props: { tasks: FIVE, loading: false, error: null, recorded: true },
    })
    expect(recorded.get('[data-testid="swarm-recorded-note"]').text()).toBe(
      'Snapshot of a recorded swarm: the task board and activity are kept with the run.',
    )
    recorded.unmount()

    const live = mount(TaskBoard, {
      props: { tasks: FIVE, loading: false, error: null, recorded: false },
    })
    expect(live.find('[data-testid="swarm-recorded-note"]').exists()).toBe(false)
    live.unmount()
  })
})
