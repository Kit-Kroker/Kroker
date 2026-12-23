import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import type { components } from '../../api/generated/control-plane/schema'
import P7RunBoardTab from './P7RunBoardTab.vue'

// T1804 RED: the Board tab (v14 §5.2; FR-RUN-004/020; FR-SWM-034;
// P:674-703). Props: the existing ones plus runId (the page head shows only
// when given: chain view yes, swarm grid no) and pullBlocked (an open
// tool.escalation disables pull). Five live-status columns, cards with pip,
// id, diverged tag, title, status line, meta, and the lock actions.

type TaskLock = components['schemas']['TaskLock']
type Task = DataPlane['schemas']['Task']

const task = (overrides: Partial<Task> & { id: string }): Task =>
  ({
    title: `Do ${overrides.id}`,
    status: 'open',
    claim: null,
    diverged: false,
    ...overrides,
  }) as Task

const claimed = (id: string, claimer: string, releasedAt: string | null = null): Task =>
  task({
    id,
    status: 'claimed',
    claim: {
      id: `clm_${id}`,
      claimer,
      fencing_value: 1,
      lease_expires_at: '2026-01-15T20:00:00Z',
      released_at: releasedAt,
    },
  })

const LOCK: TaskLock = {
  task_id: 'T-04',
  branch: 'sdlc/r-4182/T-04',
  fencing: '1',
  locked: true,
  expires_at: new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString(),
} as TaskLock

const mountTab = (props: Record<string, unknown> = {}) =>
  mount(P7RunBoardTab, {
    props: {
      loading: false,
      error: null,
      tasks: [],
      taskLocks: {},
      lockBusyTaskId: null,
      canMutate: true,
      ...props,
    },
  })

const BOARD_TASKS: Task[] = [
  task({ id: 'T-05', status: 'open' }),
  claimed('T-04', 'ses_live_01'),
  {
    ...claimed('T-06', 'ses_other_02', '2026-01-15T10:00:00Z'),
    status: 'evidence_posted',
    diverged: true,
  },
  task({ id: 'T-07', status: 'verified' }),
]

describe('P7RunBoardTab', () => {
  it('the page head shows only with a runId: Board, the context and the note', () => {
    const w = mountTab({ runId: 'run_cards_01' })
    expect(w.get('[data-testid="run-board-head"]').text()).toContain('Board')
    expect(w.get('[data-testid="run-board-context"]').text()).toBe('run_cards_01 · code · ADR-21')
    expect(w.get('[data-testid="run-board-note"]').text()).toBe(
      'Columns show the live status, which agents can move through the board API. The workflow writes authoritative_status, which scoring and /stats read. A card is marked where the two diverge.',
    )
    // no such route exists
    expect(w.text()).not.toContain('Open full Agent Board')
    w.unmount()

    const swarm = mountTab()
    expect(swarm.find('[data-testid="run-board-head"]').exists()).toBe(false)
    swarm.unmount()
  })

  it('loading and error keep their texts', () => {
    const loading = mountTab({ loading: true })
    expect(loading.text()).toContain('Loading board tasks…')
    loading.unmount()
    const failed = mountTab({ error: 'Could not load board tasks' })
    expect(failed.text()).toContain('Could not load board tasks')
    failed.unmount()
  })

  it('five columns in the contract order with pips, counts and the dashed empty card', () => {
    const w = mountTab({ tasks: BOARD_TASKS })
    const columns = w
      .findAll('[data-testid^="board-col-"]')
      .filter(
        (col) =>
          col.attributes('data-testid')?.startsWith('board-col-') &&
          !col.attributes('data-testid')?.includes('head') &&
          !col.attributes('data-testid')?.includes('count') &&
          !col.attributes('data-testid')?.includes('empty'),
      )
    expect(columns.map((c) => c.attributes('data-testid'))).toEqual([
      'board-col-open',
      'board-col-claimed',
      'board-col-evidence_posted',
      'board-col-verified',
      'board-col-rejected',
    ])
    const heads: Array<[string, string, string]> = [
      ['board-col-head-open', 'Open', 'cmp-status-pip-pending'],
      ['board-col-head-claimed', 'Claimed', 'cmp-status-pip-in_progress'],
      ['board-col-head-evidence_posted', 'Evidence posted', 'cmp-status-pip-waiting'],
      ['board-col-head-verified', 'Verified by Kroker', 'cmp-status-pip-done'],
      ['board-col-head-rejected', 'Rejected by Kroker', 'cmp-status-pip-rejected'],
    ]
    for (const [hook, label, pip] of heads) {
      const head = w.get(`[data-testid="${hook}"]`)
      expect(head.text()).toContain(label)
      expect(head.find(`.${pip}`).exists()).toBe(true)
    }
    expect(w.get('[data-testid="board-col-count-open"]').text()).toBe('1')
    expect(w.get('[data-testid="board-col-count-claimed"]').text()).toBe('1')
    expect(w.get('[data-testid="board-col-count-evidence_posted"]').text()).toBe('1')
    expect(w.get('[data-testid="board-col-count-verified"]').text()).toBe('1')
    expect(w.get('[data-testid="board-col-count-rejected"]').text()).toBe('0')
    // no rejected task: the empty column says None
    expect(w.get('[data-testid="board-col-empty-rejected"]').text()).toBe('None')
    expect(w.find('[data-testid="board-col-empty-open"]').exists()).toBe(false)
    w.unmount()
  })

  it('a card reads pip, id, diverged tag, title, status line and meta', () => {
    const w = mountTab({
      tasks: [
        { ...claimed('T-04', 'ses_live_01'), diverged: true, status: 'claimed' as const },
        claimed('T-08', 'ses_live_01', '2026-01-15T10:00:00Z'),
      ],
    })
    const diverged = w.get('[data-testid="board-task-T-04"]')
    expect(diverged.attributes('data-diverged')).toBe('true')
    expect(diverged.get('[data-testid="task-diverged-T-04"]').text()).toBe('diverged')
    expect(diverged.get('[data-testid="task-status-T-04"]').text()).toBe(
      'live claimed · authoritative status differs',
    )
    expect(diverged.get('[data-testid="task-meta-T-04"]').text()).toBe('claimed by ses_live_01')
    expect(diverged.text()).toContain('Do T-04')
    w.unmount()

    const released = mountTab({
      tasks: [claimed('T-08', 'ses_live_01', '2026-01-15T10:00:00Z')],
    })
    expect(released.get('[data-testid="task-status-T-08"]').text()).toBe('live claimed')
    expect(released.get('[data-testid="task-meta-T-08"]').text()).toBe('claim released')
    released.unmount()

    const plain = mountTab({ tasks: [task({ id: 'T-05', status: 'open' })] })
    const card = plain.get('[data-testid="board-task-T-05"]')
    expect(card.attributes('data-diverged')).toBeUndefined()
    expect(card.get('[data-testid="task-status-T-05"]').text()).toBe('live open')
    expect(card.find('[data-testid="task-meta-T-05"]').exists()).toBe(false)
    expect(card.find('[data-testid="task-diverged-T-05"]').exists()).toBe(false)
    plain.unmount()
  })

  it('lock actions: pull when free, push and release when locked, and only for canMutate', () => {
    const w = mountTab({
      tasks: [claimed('T-04', 'ses_live_01')],
      taskLocks: { 'T-04': LOCK },
    })
    expect(w.get('[data-testid="task-lock-T-04"]').text()).toContain('Locked')
    expect(w.get('[data-testid="task-lock-T-04"]').text()).toContain('sdlc/r-4182/T-04')
    expect(w.get('[data-testid="task-lock-T-04"]').text()).toMatch(/lock expires in [78]h/)
    expect(w.get('[data-testid="task-push-T-04"]').text()).toBe('Push back')
    expect(w.get('[data-testid="task-release-T-04"]').text()).toBe('Release')
    expect(w.find('[data-testid="task-pull-T-04"]').exists()).toBe(false)
    w.unmount()

    const free = mountTab({ tasks: [task({ id: 'T-05', status: 'open' })] })
    expect(free.get('[data-testid="task-pull-T-05"]').text()).toBe('Pull to local')
    free.unmount()

    const viewer = mountTab({ tasks: [task({ id: 'T-05', status: 'open' })], canMutate: false })
    expect(viewer.find('[data-testid="task-pull-T-05"]').exists()).toBe(false)
    viewer.unmount()
  })

  it('a busy lock disables its buttons', () => {
    const w = mountTab({
      tasks: [claimed('T-04', 'ses_live_01')],
      taskLocks: { 'T-04': LOCK },
      lockBusyTaskId: 'T-04',
    })
    expect((w.get('[data-testid="task-push-T-04"]').element as HTMLButtonElement).disabled).toBe(
      true,
    )
    expect((w.get('[data-testid="task-release-T-04"]').element as HTMLButtonElement).disabled).toBe(
      true,
    )
    w.unmount()
  })

  it('pullBlocked disables the pull with its sentence; push and release are not affected', () => {
    const w = mountTab({
      tasks: [claimed('T-04', 'ses_live_01'), task({ id: 'T-05', status: 'open' })],
      taskLocks: { 'T-04': LOCK },
      pullBlocked: true,
    })
    // the free task's pull is the one that blocks
    const pull = w.get('[data-testid="task-pull-T-05"]')
    expect((pull.element as HTMLButtonElement).disabled).toBe(true)
    expect(w.get('[data-testid="task-pull-blocked-T-05"]').text()).toBe(
      'Answer the tool escalation first.',
    )
    // the locked task's push and release are not affected
    expect((w.get('[data-testid="task-push-T-04"]').element as HTMLButtonElement).disabled).toBe(
      false,
    )
    expect((w.get('[data-testid="task-release-T-04"]').element as HTMLButtonElement).disabled).toBe(
      false,
    )
    w.unmount()
  })
})
