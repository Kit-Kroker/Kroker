import { describe, expect, it } from 'vitest'
import { draftLine, lastChangeLine, pipelineLabel, tabCount, usageLine } from './factory.adapter'

// T2101 RED: the Factory frame's reads (v14 §7, §7.1, §7.2; FR-FAC-001..008,
// FR-FAC-010). pipelineLabel, usageLine, draftLine, lastChangeLine and
// tabCount turn the wire shapes into the frame's words. whenText is
// shared/when.ts.

const NOW = new Date(2026, 11, 24, 18, 0)

describe('pipelineLabel', () => {
  it('names the three known definitions and passes the rest through', () => {
    expect(pipelineLabel('default')).toBe('Standard')
    expect(pipelineLabel('default-research')).toBe('Research first')
    expect(pipelineLabel('seeded')).toBe('Code only')
    expect(pipelineLabel('release_train')).toBe('release_train')
  })
})

describe('usageLine', () => {
  it('reads runs and percent; one run stays singular', () => {
    expect(usageLine({ runs: 61, completed_percent: 80 })).toBe('61 runs · 80% completed')
    expect(usageLine({ runs: 1, completed_percent: 40 })).toBe('1 run · 40% completed')
  })

  it('a part alone reads alone; nothing reads the empty line', () => {
    expect(usageLine({ runs: 61 })).toBe('61 runs')
    expect(usageLine({ runs: 1 })).toBe('1 run')
    expect(usageLine({ completed_percent: 80 })).toBe('80% completed')
    expect(usageLine(undefined)).toBe('')
    expect(usageLine({})).toBe('')
  })
})

describe('draftLine', () => {
  const changes = {
    added_steps: [{ key: 'review_pack', stage: 'build', who: 'reviewer' }] as Array<{
      key: string
      stage: 'understand' | 'design' | 'build' | 'ship'
      who: 'coordinator' | 'researcher' | 'builder' | 'reviewer' | 'auditor'
    }>,
    steps_made_live: ['lint_shim'],
    removed_steps: ['old_scan'],
    gate_policy_changes: [
      { step: 'code', policy: 'never_asks' as const },
      { step: 'merge', policy: 'asks_if_unsure' as const },
    ],
  }

  it('counts the changes and phrases each one', () => {
    expect(draftLine({ change_count: 5, changes })).toBe(
      '5 unpublished changes: added review_pack · lint_shim live · removed old_scan · code gate → never asks · merge gate → asks if unsure',
    )
  })

  it('one change reads change; a gate change names the three policies', () => {
    expect(
      draftLine({
        change_count: 1,
        changes: {
          added_steps: [],
          steps_made_live: [],
          removed_steps: [],
          gate_policy_changes: [{ step: 'plan', policy: 'always_asks' }],
        },
      }),
    ).toBe('1 unpublished change: plan gate → always asks')
  })
})

describe('lastChangeLine', () => {
  const savedAt = (d: Date) => d.toISOString()

  it('no change reads its quiet line', () => {
    expect(lastChangeLine(null, 'Ann', NOW)).toEqual({ text: 'No changes yet', when: '' })
    expect(lastChangeLine(undefined, undefined, NOW)).toEqual({
      text: 'No changes yet',
      when: '',
    })
  })

  it('the text names the version and its saver; the when rides whenText and the measurement', () => {
    const change = {
      version: 'ver_2',
      saved_at: savedAt(new Date(2026, 11, 24, 9, 30)),
      measurement_state: undefined,
    }
    expect(lastChangeLine(change, 'Ann', NOW)).toEqual({
      text: 'version ver_2 saved by Ann',
      when: 'today 09:30 · not measured',
    })
    expect(lastChangeLine(change, undefined, NOW).text).toBe('version ver_2')
  })

  it('the measurement states read their phrase; an older day rides whenText', () => {
    const base = { version: 'ver_1', saved_at: savedAt(new Date(2026, 11, 1, 8, 0)) }
    expect(lastChangeLine({ ...base, measurement_state: 'queued' }, 'Ann', NOW).when).toBe(
      'Dec 1 · 08:00 · measurement queued',
    )
    expect(lastChangeLine({ ...base, measurement_state: 'running' }, 'Ann', NOW).when).toBe(
      'Dec 1 · 08:00 · measurement running',
    )
    expect(lastChangeLine({ ...base, measurement_state: 'finished' }, 'Ann', NOW).when).toBe(
      'Dec 1 · 08:00 · measurement finished',
    )
    expect(lastChangeLine({ ...base, measurement_state: 'failed' }, 'Ann', NOW).when).toBe(
      'Dec 1 · 08:00 · measurement failed',
    )
  })
})

describe('tabCount', () => {
  it('counts the page; a remaining cursor marks the plus', () => {
    expect(tabCount(['a', 'b', 'c'], null)).toBe('3')
    expect(tabCount(['a'], 'cursor-1')).toBe('1+')
    expect(tabCount([], null)).toBe('0')
  })
})
