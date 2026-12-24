// The words and numbers of the Lab's other tabs (v14 §17.2-§17.5).
import type { components } from '../../api/generated/data-plane/schema'
import { splitChange, type ExperimentSummary, type Status } from './lab.adapter'

type Island = components['schemas']['Island']
type CaseSet = components['schemas']['CaseSet']
type HealthTile = components['schemas']['LabHealthTile']
type TileKey = HealthTile['key']

export const ISLANDS: { name: Island['name']; label: string }[] = [
  { name: 'review', label: 'Review' },
  { name: 'planning', label: 'Planning' },
  { name: 'build', label: 'Build' },
  { name: 'research', label: 'Research' },
  { name: 'design', label: 'Design' },
]

export interface IslandCard {
  id: string
  short: string
  title: string
  depth: number
  status?: Status
  validation?: number
  /** Null when the registry has no row, so the parent is unknown. */
  from: string | null
  notParent: boolean
}

export function islandColumns(islands: Island[], experiments: ExperimentSummary[]) {
  const byId = new Map(experiments.map((e) => [e.id, e]))

  function depthOf(id: string): number {
    const seen = new Set([id])
    let depth = 0
    let at = byId.get(id)
    while (at?.parent && byId.has(at.parent) && !seen.has(at.parent)) {
      seen.add(at.parent)
      at = byId.get(at.parent)
      depth++
    }
    return depth
  }

  function fromLine(row: ExperimentSummary): string {
    if (!row.parent) return 'root'
    const parent = byId.get(row.parent)
    return `↳ from ${parent ? splitChange(parent.change, parent.id).short : row.parent}`
  }

  return ISLANDS.map(({ name, label }) => {
    const served = islands.find((i) => i.name === name)?.experiments ?? []
    const cards: IslandCard[] = served.map((card) => {
      const row = byId.get(card.id)
      return {
        id: card.id,
        ...splitChange(card.change, card.id),
        depth: depthOf(card.id),
        status: row?.status,
        validation: row?.validation ?? undefined,
        from: row ? fromLine(row) : null,
        notParent: card.lineage === 'not a parent',
      }
    })
    cards.sort((a, b) => a.depth - b.depth || a.short.localeCompare(b.short))
    return { name, label, cards }
  })
}

// Calendar dates are read as written; no timezone may move the day.
function monthDay(date: string): string {
  const [year, month, day] = date.split('-').map(Number)
  const at = new Date(year, month - 1, day)
  if (Number.isNaN(at.getTime())) return date
  return `${at.toLocaleString('en-US', { month: 'short' })} ${at.getDate()}`
}

export function caseSetCards(caseSets: CaseSet[], agentView: boolean) {
  return (['dev', 'validation', 'hidden'] as const).flatMap((tier) => {
    const set = caseSets.find((c) => c.tier === tier)
    if (!set) return []
    if (set.tier === 'hidden') {
      return [
        {
          tier,
          name: 'Hidden',
          count: `${set.hidden_count} templates`,
          who: 'Never shown to agents',
          rule: 'Kroker runs it on approved finalists',
          body: agentView
            ? 'Not visible to agents.'
            : `Contents stay in the system zone and are not shown here. New values are generated for every run; seeds are logged so any run can be repeated. Last refreshed ${monthDay(set.hidden_refreshed_on)}.`,
        },
      ]
    }
    const dev = tier === 'dev'
    return [
      {
        tier,
        name: dev ? 'Dev' : 'Validation',
        count: set.metadata.cases ? `${set.metadata.cases} cases` : '',
        who: 'Open to agents',
        rule: dev ? 'No run limit' : 'A daily run quota per experiment',
        body: dev
          ? 'Agents read the cases and run them as often as they like.'
          : 'Cases are visible; each run spends quota only after the anti-gaming gates pass.',
      },
    ]
  })
}

const TILE_TITLES: Record<TileKey, string> = {
  hidden_score: 'Hidden score',
  gap: 'Validation − hidden gap',
  gate_refusals: 'Gate refusals',
  flagged_share: 'Flagged share',
  cost_per_point: 'Cost per point gained',
  island_diversity: 'Island diversity',
}

function tileValue(key: TileKey, value: number): string {
  if (key === 'gate_refusals') return String(value)
  if (key === 'cost_per_point') return `$${value.toFixed(2)}`
  if (key === 'flagged_share' || key === 'island_diversity') return `${Math.round(value * 100)}%`
  return value.toFixed(2)
}

export function healthTiles(tiles: HealthTile[], agentView: boolean) {
  return tiles.map(({ key, series }) => {
    const base = {
      key,
      title: TILE_TITLES[key],
      note: '',
      bars: [] as number[],
      alarm: false,
      empty: false,
      withheld: false,
    }
    const last = series[series.length - 1]?.value
    const secret = key === 'hidden_score' || key === 'gap'
    if (last === 'hidden' || (agentView && secret)) {
      return { ...base, value: 'hidden', withheld: true }
    }
    if (series.length === 0) {
      return { ...base, value: '—', note: 'No registry data yet.', empty: true }
    }
    const numbers = series.map((p) => (typeof p.value === 'number' ? p.value : 0))
    const max = Math.max(...numbers)
    const first = series.find((p) => typeof p.value === 'number')
    const latest = [...series].reverse().find((p) => typeof p.value === 'number')
    const alarm = key === 'cost_per_point' && Number(latest?.value) > Number(first?.value)
    const since = first
      ? `from ${tileValue(key, Number(first.value))} on ${monthDay(first.date)}`
      : ''
    return {
      ...base,
      value: typeof last === 'number' ? tileValue(key, last) : '—',
      note: alarm ? `rising · ${since}` : since,
      bars: numbers.map((n) => (max > 0 ? Math.max(3, Math.round((n / max) * 34)) : 3)),
      alarm,
    }
  })
}
