import { describe, expect, it } from 'vitest'
import { recallRow } from './recall.adapter'

// T2004 RED: the recall row read (v14 §6.2; FR-BRN-020, FR-BRN-021;
// FR-X-018). Pure: run, scope, what and the count.

describe('recallRow', () => {
  it('reads a step-scoped entry with its documents and gotchas', () => {
    const row = recallRow({
      run: 'run_1',
      step: 'code',
      session: null,
      documents: ['specs/export/plan.md', 'howtos/csv.md'],
      gotchas: ['Never trust row counts'],
    } as never)
    expect(row).toEqual({
      run: 'run_1',
      scope: 'code',
      what: 'specs/export/plan.md · howtos/csv.md · gotcha “Never trust row counts”',
      count: '3 items',
    })
  })

  it('a session-scoped entry names the session', () => {
    expect(
      recallRow({
        run: 'run_2',
        step: null,
        session: 'ses_01',
        documents: [],
        gotchas: [],
      } as never).scope,
    ).toBe('ses_01')
  })

  it('nothing recorded reads the dash scope', () => {
    expect(
      recallRow({ run: 'run_3', step: null, session: null, documents: [], gotchas: [] } as never)
        .scope,
    ).toBe('not recorded')
  })

  it('gotchas decode; the empty what reads nothing recalled; one item is singular', () => {
    expect(
      recallRow({
        run: 'run_4',
        step: 'review',
        session: null,
        documents: [],
        gotchas: ['Ship the **plan** first'],
      } as never),
    ).toEqual({
      run: 'run_4',
      scope: 'review',
      what: 'gotcha “Ship the **plan** first”',
      count: '1 item',
    })
    expect(
      recallRow({ run: 'run_5', step: null, session: null, documents: [], gotchas: [] } as never)
        .what,
    ).toBe('nothing recalled')
  })
})
