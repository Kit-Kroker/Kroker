import { describe, expect, it } from 'vitest'
import { lastRunLabel, runAsLabel, thenLabel, triggerLabel } from './automations.adapter'

// T1904 RED: the automations screen's labels (v14 §11; FR-AUT-004..007).
// Pure: the trigger and action read into words, the run-as identity reads
// against the caller, and the last run reads the newest run's outcome and
// cost — or says the list was never read.

describe('triggerLabel', () => {
  it('a schedule reads its cadence, or scheduled when none is set', () => {
    expect(triggerLabel({ kind: 'schedule', schedule: 'Every night' })).toBe('Every night')
    expect(triggerLabel({ kind: 'schedule' })).toBe('scheduled')
  })

  it('a tracker reads its intake', () => {
    expect(triggerLabel({ kind: 'tracker', tracker: 'linear' })).toBe('Linear label')
    expect(triggerLabel({ kind: 'tracker', tracker: 'github' })).toBe('GitHub label · mention')
    expect(triggerLabel({ kind: 'tracker', tracker: 'slack' })).toBe('Slack mention')
    expect(triggerLabel({ kind: 'tracker', tracker: 'sentry' })).toBe('Sentry issue')
    expect(triggerLabel({ kind: 'tracker' })).toBe('tracker')
  })

  it('the kind set is open: an unknown kind reads itself', () => {
    expect(triggerLabel({ kind: 'webhook' } as never)).toBe('webhook')
  })
})

describe('thenLabel', () => {
  it('a pipeline reads its definition, or not recorded without one', () => {
    expect(thenLabel({ kind: 'pipeline', pipeline: 'def_issue_triage' }, 'shadow')).toBe(
      'pipeline def_issue_triage',
    )
    expect(thenLabel({ kind: 'pipeline' }, 'shadow')).toBe('pipeline not recorded')
  })

  it('an agent reads its definition and the mode', () => {
    expect(thenLabel({ kind: 'agent', agent: 'agt_builder_01' }, 'live')).toBe(
      'agent agt_builder_01 · live',
    )
    expect(thenLabel({ kind: 'agent' }, 'shadow')).toBe('agent not recorded · shadow')
  })
})

describe('runAsLabel', () => {
  it('the service reads Kroker; the caller reads Me; anyone else reads as is', () => {
    expect(runAsLabel('kroker', 'usr_dana')).toBe('Kroker service')
    expect(runAsLabel('usr_dana', 'usr_dana')).toBe('Me')
    expect(runAsLabel('usr_olga', 'usr_dana')).toBe('usr_olga')
  })
})

describe('lastRunLabel', () => {
  const run = (overrides: Record<string, unknown>) =>
    ({
      id: 'run_x',
      outcome: 'completed',
      started_at: '2026-12-06T02:00:00Z',
      cost_usd: null,
      ...overrides,
    }) as never

  it('an unread list says not recorded; an empty one says not run yet', () => {
    expect(lastRunLabel(undefined)).toBe('not recorded')
    expect(lastRunLabel([])).toBe('not run yet')
  })

  it('the newest started_at wins, with its cost when it carries one', () => {
    const runs = [
      run({ id: 'run_old', outcome: 'failed', started_at: '2026-12-01T02:00:00Z', cost_usd: 1.25 }),
      run({
        id: 'run_new',
        outcome: 'completed',
        started_at: '2026-12-06T02:00:00Z',
        cost_usd: 0.42,
      }),
    ]
    expect(lastRunLabel(runs)).toBe('completed · $0.42')
    expect(lastRunLabel([run({ outcome: 'queued', started_at: '2026-12-07T09:00:00Z' })])).toBe(
      'queued',
    )
  })
})
