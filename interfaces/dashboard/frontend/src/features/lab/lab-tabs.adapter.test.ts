import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/data-plane/schema'
import { ISLANDS, caseSetCards, healthTiles, islandColumns } from './lab-tabs.adapter'

// T2107 RED: the lab tabs' reads (v14 §17.2-17.6; FR-LAB-011..014). The
// island columns with their depths, the case set cards, and the health
// tiles' values, notes, bars and alarms.

type ExperimentSummary = components['schemas']['ExperimentSummary']
type Island = components['schemas']['Island']
type CaseSet = components['schemas']['CaseSet']
type LabHealth = components['schemas']['LabHealth']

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

const card = (over: {
  id: string
  change: string
  island?: string
  lineage?: 'not a parent'
}): {
  id: string
  change: string
  island: string
  lineage?: 'not a parent'
} => ({ island: 'build', ...over })

const EXPERIMENTS: ExperimentSummary[] = [
  exp({
    id: 'exp_a',
    change: 'x-1 - root idea',
    island: 'review',
    status: 'ranked',
    validation: 0.5,
  }),
  exp({
    id: 'exp_b',
    change: 'x-2 - child of root',
    island: 'build',
    status: 'built',
    validation: 0.6,
    parent: 'exp_a',
  }),
  exp({
    id: 'exp_c',
    change: 'x-3 - grandchild',
    island: 'build',
    status: 'gated',
    parent: 'exp_b',
  }),
  exp({
    id: 'exp_flag',
    change: 'x-7 - flagged one',
    island: 'design',
    status: 'flagged',
    flag_count: 1,
  }),
]

const ISLAND_ITEMS: Island[] = [
  {
    name: 'review',
    experiments: [card({ id: 'exp_a', change: 'x-1 - root idea', island: 'review' })],
  },
  { name: 'planning', experiments: [] },
  {
    name: 'build',
    experiments: [
      card({ id: 'exp_c', change: 'x-3 - grandchild', island: 'build' }),
      card({ id: 'exp_b', change: 'x-2 - child of root', island: 'build' }),
    ],
  },
  { name: 'research', experiments: [] },
  {
    name: 'design',
    experiments: [
      card({
        id: 'exp_flag',
        change: 'x-7 - flagged one',
        island: 'design',
        lineage: 'not a parent',
      }),
    ],
  },
]

describe('ISLANDS', () => {
  it('the five islands sit in order with their labels', () => {
    expect(ISLANDS).toEqual([
      { name: 'review', label: 'Review' },
      { name: 'planning', label: 'Planning' },
      { name: 'build', label: 'Build' },
      { name: 'research', label: 'Research' },
      { name: 'design', label: 'Design' },
    ])
  })
})

describe('islandColumns', () => {
  it('always builds the five columns with their cards', () => {
    const columns = islandColumns(ISLAND_ITEMS, EXPERIMENTS)
    expect(columns.map((c) => c.name)).toEqual([
      'review',
      'planning',
      'build',
      'research',
      'design',
    ])
    expect(columns.map((c) => c.label)).toEqual([
      'Review',
      'Planning',
      'Build',
      'Research',
      'Design',
    ])
    expect(columns.find((c) => c.name === 'planning')?.cards).toEqual([])
    const build = columns.find((c) => c.name === 'build')!
    expect(build.cards.map((c) => c.id)).toEqual(['exp_b', 'exp_c'])
    expect(build.cards[0]).toEqual({
      id: 'exp_b',
      short: 'x-2',
      title: 'child of root',
      depth: 1,
      status: 'built',
      validation: 0.6,
      from: '↳ from x-1',
      notParent: false,
    })
    expect(build.cards[1]).toMatchObject({ depth: 2, from: '↳ from x-2', status: 'gated' })
    expect(build.cards[1].validation).toBeUndefined()
  })

  it('a root card reads root at depth 0; a flagged card is not a parent', () => {
    const columns = islandColumns(ISLAND_ITEMS, EXPERIMENTS)
    const review = columns.find((c) => c.name === 'review')!
    expect(review.cards[0]).toMatchObject({
      id: 'exp_a',
      short: 'x-1',
      depth: 0,
      from: 'root',
      status: 'ranked',
    })
    const design = columns.find((c) => c.name === 'design')!
    expect(design.cards[0]).toMatchObject({ notParent: true, depth: 0, from: 'root' })
  })

  it('a card without an experiments row reads a null from line', () => {
    const ghosted: Island[] = [
      {
        name: 'review',
        experiments: [card({ id: 'exp_ghost', change: 'x-9 - ghost', island: 'review' })],
      },
    ]
    const columns = islandColumns(ghosted, EXPERIMENTS)
    expect(columns[0].cards[0]).toMatchObject({ id: 'exp_ghost', from: null })
    expect(columns[0].cards[0].status).toBeUndefined()
  })

  it('the depth walk is cycle-safe', () => {
    const loop = [
      exp({ id: 'exp_x', change: 'x-5 - loop', parent: 'exp_y' }),
      exp({ id: 'exp_y', change: 'x-6 - loop back', parent: 'exp_x' }),
    ]
    const islands: Island[] = [
      {
        name: 'build',
        experiments: [card({ id: 'exp_x', change: 'x-5 - loop', island: 'build' })],
      },
    ]
    expect(islandColumns(islands, loop)[2].cards[0].depth).toBe(1)
  })
})

describe('caseSetCards', () => {
  const caseSets: CaseSet[] = [
    {
      id: 'cs_hidden',
      tier: 'hidden',
      hidden_count: 18,
      hidden_refreshed_on: '2026-12-01',
    },
    {
      id: 'cs_validation',
      tier: 'validation',
      bucket: 'lab-validation-bucket',
      metadata: { cases: '24' },
    },
    { id: 'cs_dev', tier: 'dev', bucket: 'lab-dev-bucket', metadata: {} },
  ]

  it('orders dev, validation, hidden with their words', () => {
    const cards = caseSetCards(caseSets, false)
    expect(cards.map((c) => c.tier)).toEqual(['dev', 'validation', 'hidden'])
    expect(cards[0]).toEqual({
      tier: 'dev',
      name: 'Dev',
      count: '',
      who: 'Open to agents',
      rule: 'No run limit',
      body: 'Agents read the cases and run them as often as they like.',
    })
    expect(cards[1]).toEqual({
      tier: 'validation',
      name: 'Validation',
      count: '24 cases',
      who: 'Open to agents',
      rule: 'A daily run quota per experiment',
      body: 'Cases are visible; each run spends quota only after the anti-gaming gates pass.',
    })
    expect(cards[2]).toEqual({
      tier: 'hidden',
      name: 'Hidden',
      count: '18 templates',
      who: 'Never shown to agents',
      rule: 'Kroker runs it on approved finalists',
      body: 'Contents stay in the system zone and are not shown here. New values are generated for every run; seeds are logged so any run can be repeated. Last refreshed Dec 1.',
    })
  })

  it('the agent view reads the short hidden body', () => {
    const cards = caseSetCards(caseSets, true)
    expect(cards[2].body).toBe('Not visible to agents.')
  })

  it('only the served tiers appear', () => {
    const cards = caseSetCards([caseSets[0]], false)
    expect(cards.map((c) => c.tier)).toEqual(['hidden'])
  })
})

describe('healthTiles', () => {
  const day = (date: string, value: number | null | 'hidden') => ({ date, value })

  const health: LabHealth = {
    as_of: '2026-01-15T12:00:00Z',
    tiles: [
      {
        key: 'hidden_score',
        series: [day('2026-01-08', 0.55), day('2026-01-09', 0.57), day('2026-01-10', 0.61)],
      },
      { key: 'gap', series: [day('2026-01-08', 0.07), day('2026-01-09', 'hidden')] },
      {
        key: 'gate_refusals',
        series: [day('2026-01-08', 2), day('2026-01-09', 0), day('2026-01-10', 5)],
      },
      { key: 'flagged_share', series: [day('2026-01-08', 0.11), day('2026-01-09', 0.09)] },
      {
        key: 'cost_per_point',
        series: [day('2026-01-08', 18.2), day('2026-01-09', null), day('2026-01-10', 21.4)],
      },
      { key: 'island_diversity', series: [] },
    ],
  }

  it('the six tiles read their titles, values, notes and bars', () => {
    const tiles = healthTiles(health.tiles, false)
    expect(tiles.map((t) => t.key)).toEqual([
      'hidden_score',
      'gap',
      'gate_refusals',
      'flagged_share',
      'cost_per_point',
      'island_diversity',
    ])
    expect(tiles.map((t) => t.title)).toEqual([
      'Hidden score',
      'Validation − hidden gap',
      'Gate refusals',
      'Flagged share',
      'Cost per point gained',
      'Island diversity',
    ])
    expect(tiles[0]).toMatchObject({ value: '0.61', note: 'from 0.55 on Jan 8', alarm: false })
    const scoreBars = tiles[0].bars
    expect(scoreBars.at(-1)).toBe(34)
    for (const b of scoreBars) {
      expect(b).toBeGreaterThanOrEqual(3)
      expect(b).toBeLessThanOrEqual(34)
    }
    expect(scoreBars[0]).toBeLessThan(34)
    expect(tiles[2]).toMatchObject({ value: '5', note: 'from 2 on Jan 8' })
    expect(tiles[3]).toMatchObject({ value: '9%' })
    expect(tiles[4]).toMatchObject({
      value: '$21.40',
      alarm: true,
      note: 'rising · from $18.20 on Jan 8',
    })
    expect(tiles[5]).toEqual({
      key: 'island_diversity',
      title: 'Island diversity',
      value: '—',
      note: 'No registry data yet.',
      bars: [],
      alarm: false,
      empty: true,
      withheld: false,
    })
  })

  it('a withheld last point or the agent view hides the hidden tiles', () => {
    const tiles = healthTiles(health.tiles, false)
    expect(tiles[1]).toEqual({
      key: 'gap',
      title: 'Validation − hidden gap',
      value: 'hidden',
      note: '',
      bars: [],
      alarm: false,
      empty: false,
      withheld: true,
    })
    const agent = healthTiles(health.tiles, true)
    expect(agent[0].withheld).toBe(true)
    expect(agent[0].value).toBe('hidden')
    expect(agent[1].withheld).toBe(true)
    expect(agent[2].withheld).toBe(false)
  })

  it('null points and all-zero series give 3px bars', () => {
    const tiles = healthTiles(health.tiles, false)
    expect(tiles[4].bars[1]).toBe(3)
    expect(tiles[4].bars.at(-1)).toBe(34)
    const zeros: LabHealth = {
      as_of: '2026-01-15T12:00:00Z',
      tiles: [
        {
          key: 'gate_refusals',
          series: [day('2026-01-08', 0), day('2026-01-09', 0)],
        },
      ],
    }
    expect(healthTiles(zeros.tiles, false)[0].bars).toEqual([3, 3])
  })
})
