import { describe, expect, it } from 'vitest'
import {
  deltaLabel,
  deltaTone,
  kpiValue,
  labValue,
  longestWait,
  modeRow,
  outcomeSegments,
  returnPerDollar,
  selectedWeeks,
  sourceRow,
  sparkPoints,
  stageRows,
} from './metrics.adapter'

// T1905 RED: the metrics screen's reads (v14 §12; FR-RD-010..014, AS-RD-02,
// AS-RD-03, FR-X-018). Pure: every block's figures read from the wire, and
// what the wire does not carry reads 'not measured' or 'not recorded' —
// never invented.

const tile = (value: number | null, unit: 'usd' | 'runs' | 'runs_per_week' | 'seconds') => ({
  value,
  unit,
  sparkline: [] as number[],
  delta: null as number | null,
})

describe('kpiValue', () => {
  it('a null value is not measured; each unit reads its own way', () => {
    expect(kpiValue(tile(null, 'usd'))).toBe('not measured')
    expect(kpiValue(tile(4.82, 'usd'))).toBe('$4.82')
    expect(kpiValue(tile(37, 'runs'))).toBe('37')
    expect(kpiValue(tile(12.5, 'runs_per_week'))).toBe('12.5')
    expect(kpiValue(tile(260, 'seconds'))).toBe('4m')
    expect(kpiValue(tile(15600, 'seconds'))).toBe('4h 20m')
  })
})

describe('deltaLabel', () => {
  it('reads no data, no change, or the signed move against the previous period', () => {
    expect(deltaLabel(tile(null, 'runs'), '30d')).toBe('no change data')
    expect(deltaLabel({ ...tile(0, 'runs'), delta: 0 }, '30d')).toBe(
      'no change vs the previous 30d',
    )
    expect(deltaLabel({ ...tile(4, 'runs'), delta: 4 }, '30d')).toBe('+4 vs the previous 30d')
    expect(deltaLabel({ ...tile(12.02, 'usd'), delta: -0.31 }, '30d')).toBe(
      '−$0.31 vs the previous 30d',
    )
    expect(deltaLabel({ ...tile(12.5, 'runs_per_week'), delta: 0.5 }, '30d')).toBe(
      '+0.5 vs the previous 30d',
    )
    expect(deltaLabel({ ...tile(5400, 'seconds'), delta: -120 }, '30d')).toBe(
      '−2m vs the previous 30d',
    )
    // the period names the comparison
    expect(deltaLabel({ ...tile(4, 'runs'), delta: 4 }, '7d')).toBe('+4 vs the previous 7d')
  })
})

describe('deltaTone', () => {
  it('down is good for cost and wait; up is good for the other two; flat otherwise', () => {
    expect(deltaTone('cost_per_merged_pr', -1)).toBe('good')
    expect(deltaTone('cost_per_merged_pr', 1)).toBe('bad')
    expect(deltaTone('median_wait_on_you', -5)).toBe('good')
    expect(deltaTone('median_wait_on_you', 5)).toBe('bad')
    expect(deltaTone('finished_without_person', 3)).toBe('good')
    expect(deltaTone('finished_without_person', -3)).toBe('bad')
    expect(deltaTone('merged_prs_per_week', 2)).toBe('good')
    expect(deltaTone('merged_prs_per_week', -2)).toBe('bad')
    expect(deltaTone('finished_without_person', 0)).toBe('flat')
    expect(deltaTone('cost_per_merged_pr', null)).toBe('flat')
  })
})

describe('sparkPoints', () => {
  it('maps the values into 120x34, max at the top, ends pinned to the edges', () => {
    expect(sparkPoints([0, 1])).toBe('0,34 120,0')
    const three = sparkPoints([0, 0.5, 1]).split(' ')
    expect(three).toHaveLength(3)
    expect(three[0]).toBe('0,34')
    expect(three[1]).toBe('60,17') // halfway between the bottom and the top
    expect(three[2]).toBe('120,0')
    const rise = sparkPoints([10, 20, 15]).split(' ')
    expect(rise[0]).toBe('0,34') // the minimum sits at the bottom
    expect(rise[1]).toBe('60,0') // the maximum sits at the top
  })

  it('under two values there are no points', () => {
    expect(sparkPoints([])).toBe('')
    expect(sparkPoints([4])).toBe('')
  })
})

describe('modeRow', () => {
  const quality = {
    cases: 12,
    verified_share: 0.81,
    rework: 1.5,
    merged: 9,
    cost_usd: { amount: 120.2, currency: 'USD' },
  }
  it('reads the share, the per-case cost and the rework', () => {
    expect(modeRow(quality)).toEqual({
      cases: 12,
      quality: '81%',
      cost: '$10.02',
      time: 'not recorded',
      rework: '1.50',
    })
  })

  it('without a case everything unmeasured; without pricing the cost reads unpriced', () => {
    expect(
      modeRow({ ...quality, cases: 0, verified_share: null, rework: null, cost_usd: null }),
    ).toEqual({
      cases: 0,
      quality: 'not measured',
      cost: 'not measured',
      time: 'not recorded',
      rework: 'not measured',
    })
    expect(modeRow({ ...quality, cost_usd: null }).cost).toBe('unpriced')
  })
})

describe('labValue', () => {
  const series = (values: Array<number | 'hidden' | null>) =>
    values.map((value, i) => ({ date: `2026-01-0${i + 1}`, value }))

  it('the last point reads: hidden, not measured, integer, or two decimals', () => {
    expect(labValue(series([0.6, 'hidden']))).toBe('hidden')
    expect(labValue(series([0.6, null]))).toBe('not measured')
    expect(labValue([])).toBe('not measured')
    expect(labValue(series([0.4, 7]))).toBe('7')
    expect(labValue(series([0.4, 0.8159]))).toBe('0.82')
  })
})

describe('outcomeSegments', () => {
  it('reads the four outcomes in order, then the rest, leaving zeros out', () => {
    expect(
      outcomeSegments({
        week_start: '2026-01-05',
        by_outcome: { completed: 3, revised: 2, failed: 1, escalated: 0 },
        total: 6,
      }),
    ).toEqual([
      { outcome: 'completed', count: 3 },
      { outcome: 'failed', count: 1 },
      { outcome: 'other', count: 2 },
    ])
    expect(
      outcomeSegments({ week_start: '2026-01-05', by_outcome: { rejected: 4 }, total: 4 }),
    ).toEqual([{ outcome: 'rejected', count: 4 }])
  })
})

describe('selectedWeeks', () => {
  it('a week per period: 1, 4, 12', () => {
    expect(selectedWeeks('7d')).toBe(1)
    expect(selectedWeeks('30d')).toBe(4)
    expect(selectedWeeks('90d')).toBe(12)
  })
})

describe('stageRows', () => {
  const stages = [
    { stage: 'code', elapsed_s: 15600, share: 0.31 },
    { stage: 'review', elapsed_s: 10000, share: 0.2 },
    { stage: 'qa', elapsed_s: 7500, share: 0.15 },
    { stage: 'planning', elapsed_s: 6000, share: 0.12 },
    { stage: 'architecture', elapsed_s: 5000, share: 0.1 },
    { stage: 'quality_gate', elapsed_s: 3500, share: 0.07 },
    { stage: 'intake', elapsed_s: 2500, share: 0.05 },
  ] as never[]

  it('sorts by share, labels the gate, and folds the tail into Other', () => {
    const rows = stageRows(stages) as Array<{ stage: string; label: string; share: number }>
    expect(rows.map((r) => r.stage)).toEqual([
      'code',
      'review',
      'qa',
      'planning',
      'architecture',
      'quality_gate',
      'other',
    ])
    expect(rows[5].label).toBe('Quality gate')
    expect(rows[6].label).toBe('Other (1 stage)')
    expect(rows[6].share).toBeCloseTo(0.05, 5)
    expect(rows[6].elapsed_s ?? 0).toBe(2500)
  })

  it('six stages or fewer carry no Other row', () => {
    const six = (stages as Array<Record<string, number | string>>).slice(0, 6) as never[]
    expect(stageRows(six)).toHaveLength(6)
  })
})

describe('longestWait', () => {
  const byRole = {
    owner: { median_s: null, decisions: 0 },
    tech_lead: { median_s: 7200, decisions: 7 },
    developer: { median_s: 3600, decisions: 5 },
  } as never

  it('the largest non-null median names its role', () => {
    expect(longestWait(byRole)).toEqual({ role: 'Tech lead', median_s: 7200, decisions: 7 })
    expect(longestWait({ owner: { median_s: null, decisions: 0 } } as never)).toBeNull()
  })
})

describe('returnPerDollar', () => {
  it('hours times rate over the cost per merged PR', () => {
    expect(returnPerDollar(10, 90, 12.02)).toBeCloseTo(74.88, 1)
    expect(returnPerDollar(4, 90, 12.02)).toBeCloseTo(29.95, 1)
    expect(returnPerDollar(4, 90, null)).toBeNull()
    expect(returnPerDollar(4, 90, 0)).toBeNull()
  })
})

describe('sourceRow', () => {
  const row = (over: Record<string, unknown>) =>
    ({
      source: 'console',
      runs: 20,
      merged: 15,
      unpriced_runs: 0,
      cost_usd: { amount: 151.8, currency: 'USD' },
      ...over,
    }) as never

  it('reads items, the merged share and the per-PR cost', () => {
    expect(sourceRow(row({}))).toEqual({
      items: 20,
      mergedPct: 75,
      perPr: '$10.12',
    })
    expect(sourceRow(row({ runs: 0, merged: 0, cost_usd: null })).mergedPct).toBe(0)
    expect(sourceRow(row({ cost_usd: { amount: 42.54, currency: 'USD' }, merged: 6 })).perPr).toBe(
      '$7.09',
    )
  })

  it('unpriced runs read unpriced; priced-none or nothing merged reads not measured', () => {
    expect(sourceRow(row({ cost_usd: null, unpriced_runs: 2 })).perPr).toBe('unpriced')
    expect(sourceRow(row({ cost_usd: null, unpriced_runs: 0 })).perPr).toBe('not measured')
    expect(sourceRow(row({ merged: 0 })).perPr).toBe('not measured')
  })
})
