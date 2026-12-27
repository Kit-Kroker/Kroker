// The metrics screen's reads (v14 §12; FR-RD-010..014, FR-X-018). What the
// wire does not carry reads "not measured" or "not recorded", never a number.

import type { components, operations } from '../../api/generated/control-plane/schema'
import type { components as dataComponents } from '../../api/generated/data-plane/schema'
import { elapsedLabel } from '../../shared/elapsed'

type KpiTile = components['schemas']['KpiTile']
type RunTime = operations['metrics_getRunTime']['responses'][200]['content']['application/json']
type ClosedRuns =
  operations['metrics_getClosedRunsPerWeek']['responses'][200]['content']['application/json']
type BySource = operations['metrics_getBySource']['responses'][200]['content']['application/json']
type ChainVsSwarm =
  operations['metrics_getChainVsSwarm']['responses'][200]['content']['application/json']
type DecisionWaits =
  operations['metrics_getDecisionWaits']['responses'][200]['content']['application/json']

export type Period = '7d' | '30d' | '90d'
export type KpiKey =
  'finished_without_person' | 'cost_per_merged_pr' | 'merged_prs_per_week' | 'median_wait_on_you'
export type Tone = 'good' | 'bad' | 'flat'
export type DayPoint = dataComponents['schemas']['DayPoint']

export const PERIOD_DAYS: Record<Period, number> = { '7d': 7, '30d': 30, '90d': 90 }

const usd = (amount: number): string => `$${amount.toFixed(2)}`

function amountLabel(unit: KpiTile['unit'], value: number): string {
  if (unit === 'usd') return usd(value)
  if (unit === 'seconds') return elapsedLabel(value)
  return String(value)
}

export function kpiValue(tile: KpiTile): string {
  return tile.value === null ? 'not measured' : amountLabel(tile.unit, tile.value)
}

export function deltaLabel(tile: KpiTile, period: Period): string {
  if (tile.delta === null) return 'no change data'
  if (tile.delta === 0) return `no change vs the previous ${period}`
  const sign = tile.delta > 0 ? '+' : '−'
  return `${sign}${amountLabel(tile.unit, Math.abs(tile.delta))} vs the previous ${period}`
}

const DOWN_IS_GOOD: KpiKey[] = ['cost_per_merged_pr', 'median_wait_on_you']

export function deltaTone(key: KpiKey, delta: number | null): Tone {
  if (delta === null || delta === 0) return 'flat'
  return delta < 0 === DOWN_IS_GOOD.includes(key) ? 'good' : 'bad'
}

/** Polyline points in a 120×34 box, the largest value at the top. */
export function sparkPoints(values: number[]): string {
  if (values.length < 2) return ''
  const min = Math.min(...values)
  const span = Math.max(...values) - min
  const round = (n: number) => Number(n.toFixed(2))
  return values
    .map((v, i) => {
      const y = span === 0 ? 17 : 34 - ((v - min) / span) * 34
      return `${round((i / (values.length - 1)) * 120)},${round(y)}`
    })
    .join(' ')
}

export function modeRow(quality: ChainVsSwarm['chain']) {
  const { cases, verified_share, rework, cost_usd } = quality
  const cost = cases === 0 ? 'not measured' : cost_usd ? usd(cost_usd.amount / cases) : 'unpriced'
  return {
    cases,
    quality: verified_share === null ? 'not measured' : `${Math.round(verified_share * 100)}%`,
    cost,
    time: 'not recorded',
    rework: rework === null ? 'not measured' : rework.toFixed(2),
  }
}

export function labValue(series: DayPoint[]): string {
  const value = series[series.length - 1]?.value
  if (value === 'hidden') return 'hidden'
  if (typeof value !== 'number') return 'not measured'
  return Number.isInteger(value) ? String(value) : value.toFixed(2)
}

export const OUTCOMES = ['completed', 'escalated', 'failed', 'rejected'] as const

/** The four outcomes in stacking order, then everything else as one. */
export function outcomeSegments(week: ClosedRuns['weeks'][number]) {
  const known: readonly string[] = OUTCOMES
  const other = Object.entries(week.by_outcome)
    .filter(([outcome]) => !known.includes(outcome))
    .reduce((sum, [, count]) => sum + count, 0)
  return [
    ...OUTCOMES.map((outcome) => ({
      outcome: outcome as string,
      count: week.by_outcome[outcome] ?? 0,
    })),
    { outcome: 'other', count: other },
  ].filter((segment) => segment.count > 0)
}

export function selectedWeeks(period: Period): number {
  return { '7d': 1, '30d': 4, '90d': 12 }[period]
}

const sentence = (word: string): string => {
  const text = word.replace(/_/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** The six largest stages by share; the rest fold into one row. */
export function stageRows(stages: RunTime['stages']) {
  const sorted = [...stages].sort((a, b) => b.share - a.share)
  const rows = sorted.slice(0, 6).map((s) => ({
    stage: s.stage as string,
    label: s.stage === 'qa' ? 'QA' : sentence(s.stage),
    share: s.share,
    elapsed_s: s.elapsed_s,
  }))
  const rest = sorted.slice(6)
  if (rest.length) {
    rows.push({
      stage: 'other',
      label: `Other (${rest.length} ${rest.length === 1 ? 'stage' : 'stages'})`,
      share: rest.reduce((sum, s) => sum + s.share, 0),
      elapsed_s: rest.reduce((sum, s) => sum + s.elapsed_s, 0),
    })
  }
  return rows
}

export function longestWait(byRole: DecisionWaits['by_role']) {
  let longest: { role: string; median_s: number; decisions: number } | null = null
  for (const [role, waits] of Object.entries(byRole)) {
    if (waits.median_s === null || (longest && waits.median_s <= longest.median_s)) continue
    longest = { role: sentence(role), median_s: waits.median_s, decisions: waits.decisions }
  }
  return longest
}

export function returnPerDollar(hours: number, rate: number, costPerPr: number | null) {
  return costPerPr ? (hours * rate) / costPerPr : null
}

export function sourceRow(row: BySource['sources'][number]) {
  let perPr = 'not measured'
  if (!row.cost_usd && row.unpriced_runs > 0) perPr = 'unpriced'
  else if (row.cost_usd && row.merged > 0) perPr = usd(row.cost_usd.amount / row.merged)
  return {
    items: row.runs,
    mergedPct: row.runs === 0 ? 0 : Math.round((row.merged / row.runs) * 100),
    perPr,
  }
}
