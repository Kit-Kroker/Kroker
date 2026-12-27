import { afterEach, describe, expect, it } from 'vitest'
import { chatRows } from './shellChats'
import type { RunCard, Thread } from '../api/generated/control-plane/schema'
import { resetClassBDecoder, setClassBDecoder } from '../shared/classB'
import type { SidebarChatItem } from '@kroker/ui'

// T1401 (FR-SH-003/004/008): the sidebar chat list is derived from threads
// plus the runs the shell already holds. The adapter owns the status/needs/
// closed/tooltip mapping and the ordering; the component only renders.

const NOW = new Date('2026-12-16T12:00:00Z')

const thread = (over: Partial<Thread> & { id: string }): Thread => ({
  id: over.id,
  project_id: 'prj_billing_01',
  title: null,
  visibility: 'project',
  pinned: false,
  participants: [],
  run_id: null,
  created_at: '2026-12-16T08:00:00Z',
  last_message_at: '2026-12-16T11:00:00Z',
  ...over,
})

const run = (over: Partial<RunCard> & { id: string }): RunCard =>
  ({
    id: over.id,
    project: { id: 'prj_billing_01', name: 'Billing' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: null,
    title: `run ${over.id}`,
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' },
    started_at: '2026-12-16T10:00:00Z',
    ended_at: null,
    elapsed_s: 0,
    cost_usd: null,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    ...over,
  }) as RunCard

const ctx = { pinned: new Set<string>(), activeId: null as string | null, now: NOW }

afterEach(() => resetClassBDecoder())

describe('chatRows', () => {
  it('a thread with no run (or a run the shell does not hold) is a plain chat', () => {
    const rows = chatRows(
      [
        thread({ id: 't1', last_message_at: '2026-12-16T11:59:40Z' }),
        thread({ id: 't2', run_id: 'run_missing', last_message_at: '2026-12-16T11:59:40Z' }),
      ],
      {},
      { ...ctx, now: new Date('2026-12-16T11:59:40Z') },
    )
    for (const row of rows) {
      expect(row.status, `${row.id} status`).toBe('chat')
      expect(row.needsYou, `${row.id} needsYou`).toBe(false)
      expect(row.closed, `${row.id} closed`).toBe(false)
    }
    // source · age, with the middle segment omitted
    expect(rows[0].tooltip).toBe('chat · now')
    expect(rows[0].subtitle).toBe('chat · now')
  })

  it('a running run that needs me maps to waiting and the you tooltip', () => {
    const rows = chatRows(
      [thread({ id: 't1', run_id: 'run_1', title: 'Sync Linear labels' })],
      { run_1: run({ id: 'run_1', needs_me: true, started_at: '2026-12-16T09:00:00Z' }) },
      ctx,
    )
    expect(rows[0].status).toBe('waiting')
    expect(rows[0].needsYou).toBe(true)
    expect(rows[0].closed).toBe(false)
    expect(rows[0].tooltip).toBe('linear · waiting on you · 3h')
    expect(rows[0].subtitle).toBe(rows[0].tooltip)
  })

  it('a running run waiting on someone maps to waiting on them', () => {
    const rows = chatRows(
      [thread({ id: 't1', run_id: 'run_1' })],
      {
        run_1: run({
          id: 'run_1',
          waiting_on: 'Dana',
          started_at: '2026-12-16T10:00:00Z',
        }),
      },
      ctx,
    )
    expect(rows[0].status).toBe('waiting')
    expect(rows[0].needsYou).toBe(false)
    expect(rows[0].tooltip).toBe('linear · waiting on Dana · 2h')
  })

  it('final and verbatim outcomes are not waiting and close per the open set', () => {
    const cases: Array<[RunCard['outcome'], boolean]> = [
      ['completed', true],
      ['failed', true],
      ['rejected', true],
      ['escalated', true],
      ['queued', false],
      ['running', false],
    ]
    for (const [outcome, closed] of cases) {
      const rows = chatRows(
        [thread({ id: 't1', run_id: 'run_1' })],
        {
          run_1: run({
            id: 'run_1',
            outcome,
            ended_at: '2026-12-14T12:00:00Z',
          }),
        },
        ctx,
      )
      expect(rows[0].status, `${outcome} status`).toBe(outcome)
      expect(rows[0].closed, `${outcome} closed`).toBe(closed)
      expect(rows[0].needsYou, `${outcome} needsYou`).toBe(false)
    }
  })

  it('an unknown outcome stays verbatim, open, and is never closed', () => {
    const rows = chatRows(
      [thread({ id: 't1', run_id: 'run_1' })],
      { run_1: run({ id: 'run_1', outcome: 'paused' as RunCard['outcome'] }) },
      ctx,
    )
    expect(rows[0].status).toBe('paused')
    expect(rows[0].closed).toBe(false)
  })

  it('titles decode through classB and default to Untitled chat', () => {
    setClassBDecoder((value) => value.replace(/^b64:/, ''))
    const rows = chatRows(
      [thread({ id: 't1', title: 'b64:Sync Linear labels' }), thread({ id: 't2' })],
      {},
      ctx,
    )
    expect(rows[0].title).toBe('Sync Linear labels')
    expect(rows[1].title).toBe('Untitled chat')
  })

  it('carries mode, pinned (own or caller-pinned), and active', () => {
    const rows = chatRows(
      [
        thread({ id: 't_chain', run_id: 'run_chain' }),
        thread({ id: 't_swarm', run_id: 'run_swarm', pinned: true }),
        thread({ id: 't_ctx_pinned' }),
        thread({ id: 't_active' }),
      ],
      {
        run_chain: run({ id: 'run_chain', mode: 'chain' }),
        run_swarm: run({ id: 'run_swarm', mode: 'swarm' }),
      },
      { pinned: new Set(['t_ctx_pinned']), activeId: 't_active', now: NOW },
    )
    const byId = Object.fromEntries(rows.map((row) => [row.id, row])) as Record<
      string,
      SidebarChatItem
    >
    expect(byId.t_chain.mode).toBe('chain')
    expect(byId.t_swarm.mode).toBe('swarm')
    // a chat with no run carries no mode
    expect(byId.t_ctx_pinned.mode).toBeUndefined()
    expect(byId.t_swarm.pinned).toBe(true)
    expect(byId.t_ctx_pinned.pinned).toBe(true)
    expect(byId.t_chain.pinned).toBe(false)
    expect(byId.t_active.active).toBe(true)
    expect(byId.t_chain.active).toBe(false)
  })

  it('orders needs-you first, then newest age first', () => {
    const rows = chatRows(
      [
        thread({ id: 't_old_done', run_id: 'run_old_done' }),
        thread({ id: 't_recent_queued', run_id: 'run_recent_queued' }),
        thread({ id: 't_mid_running', run_id: 'run_mid_running' }),
        thread({ id: 't_needs_you', run_id: 'run_needs_you' }),
      ],
      {
        run_old_done: run({
          id: 'run_old_done',
          outcome: 'completed',
          started_at: '2026-12-14T12:00:00Z',
          ended_at: '2026-12-14T13:00:00Z',
        }),
        run_recent_queued: run({
          id: 'run_recent_queued',
          outcome: 'queued',
          started_at: '2026-12-16T11:55:00Z',
        }),
        run_mid_running: run({
          id: 'run_mid_running',
          started_at: '2026-12-16T11:30:00Z',
        }),
        run_needs_you: run({
          id: 'run_needs_you',
          needs_me: true,
          started_at: '2026-12-16T09:00:00Z',
        }),
      },
      ctx,
    )
    expect(rows.map((row) => row.id)).toEqual([
      't_needs_you',
      't_recent_queued',
      't_mid_running',
      't_old_done',
    ])
  })

  it('ages from the run end (then start), else from the thread activity', () => {
    const rows = chatRows(
      [
        thread({ id: 't_done', run_id: 'run_done', last_message_at: '2026-12-16T11:59:00Z' }),
        thread({ id: 't_chat_now', last_message_at: '2026-12-16T11:59:45Z' }),
        // no last_message_at: the created_at carries the age
        thread({ id: 't_chat_hours', last_message_at: null, created_at: '2026-12-16T09:00:00Z' }),
        thread({ id: 't_chat_days', last_message_at: '2026-12-14T06:00:00Z' }),
      ],
      {
        run_done: run({
          id: 'run_done',
          outcome: 'failed',
          started_at: '2026-12-16T09:00:00Z',
          ended_at: '2026-12-16T11:55:00Z',
        }),
      },
      ctx,
    )
    const byId = Object.fromEntries(rows.map((row) => [row.id, row])) as Record<
      string,
      SidebarChatItem
    >
    // the run's ended_at wins over the thread's newer last_message_at
    expect(byId.t_done.tooltip).toBe('linear · failed · 5m')
    expect(byId.t_chat_now.tooltip).toBe('chat · now')
    // no last_message_at: the created_at carries the age
    expect(byId.t_chat_hours.tooltip).toBe('chat · 3h')
    expect(byId.t_chat_days.tooltip).toBe('chat · 2d')
  })
})
