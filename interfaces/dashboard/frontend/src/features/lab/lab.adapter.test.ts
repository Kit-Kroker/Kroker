import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/data-plane/schema'
import {
  STATUSES,
  cost,
  duration,
  finalistLine,
  gapHigh,
  gapText,
  hiddenText,
  lineage,
  score,
  splitChange,
  stageCounts,
  writerName,
} from './lab.adapter'

// T2106 RED: the lab reads (v14 §17, §17.1; FR-LAB-001, 002, 010). The
// change split, the stage counts, the sentinel text, the number formats,
// the lineage walk and the finalist line.

type ExperimentSummary = components['schemas']['ExperimentSummary']
type Finalist = components['schemas']['Finalist']

const exp = (
  over: Partial<ExperimentSummary> & { id: string; change: string },
): ExperimentSummary =>
  ({
    island: 'build',
    author: 'usr_tess',
    status: 'scored',
    hidden: null,
    gap: null,
    flag_count: 0,
    ...over,
  }) as ExperimentSummary

describe('STATUSES', () => {
  it('the lifecycle sits in its order', () => {
    expect(STATUSES).toEqual([
      'proposed',
      'ranked',
      'built',
      'gated',
      'rejected',
      'evaluated',
      'flagged',
      'archived',
      'finalist',
      'approved',
      'scored',
    ])
  })
})

describe('splitChange', () => {
  it('the prefix becomes the short id and the rest the title', () => {
    expect(splitChange('x-118 - retrieve the gate checklist', 'exp_1')).toEqual({
      short: 'x-118',
      title: 'retrieve the gate checklist',
    })
  })

  it('a change without the prefix keeps the id as short', () => {
    expect(splitChange('no prefix here', 'exp_9')).toEqual({
      short: 'exp_9',
      title: 'no prefix here',
    })
  })
})

describe('stageCounts', () => {
  it('counts the present statuses in STATUSES order', () => {
    const rows = [
      exp({ id: 'a', change: 'a', status: 'scored' }),
      exp({ id: 'b', change: 'b', status: 'finalist' }),
      exp({ id: 'c', change: 'c', status: 'scored' }),
      exp({ id: 'd', change: 'd', status: 'proposed' }),
      exp({ id: 'e', change: 'e', status: 'scored' }),
    ]
    expect(stageCounts(rows)).toEqual([
      { status: 'proposed', count: 1 },
      { status: 'finalist', count: 1 },
      { status: 'scored', count: 3 },
    ])
  })

  it('statuses outside the lifecycle are not counted', () => {
    const rows = [
      exp({ id: 'a', change: 'a', status: 'scored' }),
      exp({ id: 'b', change: 'b', status: 'weird' as never }),
    ]
    expect(stageCounts(rows)).toEqual([{ status: 'scored', count: 1 }])
  })
})

describe('hiddenText and gapText', () => {
  it('the sentinel and the agent view read hidden; an unmeasured score the dash', () => {
    expect(hiddenText(0.62, false)).toBe('0.62')
    expect(hiddenText('hidden', false)).toBe('hidden')
    expect(hiddenText(null, false)).toBe('—')
    expect(hiddenText(undefined, false)).toBe('—')
    expect(hiddenText(null, true)).toBe('hidden')
    expect(hiddenText(0.62, true)).toBe('hidden')
  })

  it('the gap reads the dash for the sentinel, the agent view and missing numbers', () => {
    expect(gapText(0.14, false)).toBe('0.14')
    expect(gapText(null, false)).toBe('—')
    expect(gapText('hidden', false)).toBe('—')
    expect(gapText(0.14, true)).toBe('—')
  })

  it('the gap is high above 0.08 and never in agent view', () => {
    expect(gapHigh(0.14, false)).toBe(true)
    expect(gapHigh(0.08, false)).toBe(false)
    expect(gapHigh(0.14, true)).toBe(false)
    expect(gapHigh(null, false)).toBe(false)
  })
})

describe('score, cost and duration', () => {
  it('scores read two decimals or the dash', () => {
    expect(score(0.916)).toBe('0.92')
    expect(score(null)).toBe('—')
    expect(score(undefined)).toBe('—')
  })

  it('costs read their dollar amount or the dash', () => {
    expect(cost(0.42)).toBe('$0.42')
    expect(cost(null)).toBe('—')
    expect(cost(undefined)).toBe('—')
  })

  it('durations read milliseconds under a second and seconds above', () => {
    expect(duration(undefined)).toBe('—')
    expect(duration(null)).toBe('—')
    expect(duration(840)).toBe('840 ms')
    expect(duration(1800)).toBe('1.8 s')
    expect(duration(1000)).toBe('1.0 s')
  })
})

describe('lineage', () => {
  const root = exp({
    id: 'exp_a',
    change: 'x-1 - the first idea',
    island: 'review',
    validation: 0.8,
  })
  const middle = exp({ id: 'exp_b', change: 'x-2 - build on it', parent: 'exp_a', island: 'build' })
  const child = exp({ id: 'exp_c', change: 'x-3 - go further', parent: 'exp_b', island: 'build' })

  it('walks the parents child first', () => {
    expect(lineage('exp_c', [root, middle, child])).toEqual([
      { id: 'exp_c', short: 'x-3', title: 'go further', validation: undefined },
      { id: 'exp_b', short: 'x-2', title: 'build on it', validation: undefined },
      { id: 'exp_a', short: 'x-1', title: 'the first idea', validation: 0.8 },
    ])
  })

  it('a missing parent stops the walk; a cycle stops too', () => {
    const orphan = exp({ id: 'exp_d', change: 'x-4 - lost parent', parent: 'exp_missing' })
    expect(lineage('exp_d', [orphan])).toEqual([
      { id: 'exp_d', short: 'x-4', title: 'lost parent', validation: undefined },
    ])
    const x = exp({ id: 'exp_x', change: 'x-5 - loop', parent: 'exp_y' })
    const y = exp({ id: 'exp_y', change: 'x-6 - loop back', parent: 'exp_x' })
    expect(lineage('exp_x', [x, y]).map((e) => e.id)).toEqual(['exp_x', 'exp_y'])
  })
})

describe('finalistLine', () => {
  const finalist = (id: string, change: string, approval?: 'approved' | 'not approved'): Finalist =>
    ({
      experiment: { id, change, island: 'build' },
      validation: 0.6,
      ...(approval === undefined ? {} : { approval }),
    }) as Finalist

  it('no waiting finalist reads null', () => {
    expect(finalistLine([finalist('exp_1', 'x-1 - done', 'approved')])).toBeNull()
    expect(finalistLine([])).toBeNull()
  })

  it('one, two and three waiting finalists read their sentences', () => {
    expect(finalistLine([finalist('exp_1', 'x-121 - retrieve the gate checklist')])).toBe(
      '1 finalist waits on the DRI today: x-121.',
    )
    expect(
      finalistLine([
        finalist('exp_1', 'x-118 - cut the prompt', 'not approved'),
        finalist('exp_2', 'x-121 - retrieve the gate checklist'),
      ]),
    ).toBe('2 finalists wait on the DRI today: x-118 and x-121.')
    expect(
      finalistLine([
        finalist('exp_1', 'x-1 - one'),
        finalist('exp_2', 'x-2 - two', 'not approved'),
        finalist('exp_3', 'x-3 - three'),
      ]),
    ).toBe('3 finalists wait on the DRI today: x-1, x-2 and x-3.')
  })
})

describe('writerName', () => {
  it('the system writer reads Kroker; people read their name; others stay raw', () => {
    const people = new Map([['usr_tess', 'Tess']])
    expect(writerName('sys_kroker', people)).toBe('Kroker')
    expect(writerName('usr_tess', people)).toBe('Tess')
    expect(writerName('usr_unknown', people)).toBe('usr_unknown')
  })
})
