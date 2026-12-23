import { describe, expect, it } from 'vitest'
import { CANONICAL_STAGES, armRows, heatRows } from './compare.adapter'

// T1902 RED: Compare's reads (v14 §5.4; FR-FAC-021). Pure: armRows shapes
// the arms table (SC composite, percent, the best mark); heatRows gives the
// heatmap its 18 blank stage columns — the contract carries no per-stage
// figures (FR-X-018), only the rework edges.

import type { components } from '../../api/generated/control-plane/schema'

type CompareData = components['schemas']['CompareView']

const view = (overrides: Partial<CompareData> = {}): CompareData =>
  ({
    arms: [
      { graph: 'standard', version: 'ver_a' },
      { graph: 'standard', version: 'ver_b' },
      { graph: 'research-first', version: 'ver_c' },
    ],
    weights: { quality: 0.6, cost: 0.2, speed: 0.2 },
    composite: { ver_a: 0.87, ver_b: 0.87 },
    rework_heatmap: [],
    ...overrides,
  }) as CompareData

describe('CANONICAL_STAGES', () => {
  it('names the 18 canonical stages in heatmap.py’s order', () => {
    expect(CANONICAL_STAGES).toEqual([
      'intake',
      'constitution',
      'context',
      'requirements',
      'research',
      'clarify',
      'architecture',
      'planning',
      'code',
      'review',
      'adversary',
      'handoff',
      'deep_review',
      'analyze',
      'qa',
      'quality_gate',
      'deploy',
      'retro',
    ])
    expect(CANONICAL_STAGES).toHaveLength(18)
  })
})

describe('armRows', () => {
  it('keeps the wire order and reads the composite per version', () => {
    const rows = armRows(view())
    expect(rows.map((r) => r.key)).toEqual([
      'standard:ver_a',
      'standard:ver_b',
      'research-first:ver_c',
    ])
    expect(rows[0].graph).toBe('standard')
    expect(rows[0].version).toBe('ver_a')
    expect(rows[0].sc).toBe(0.87)
    expect(rows[0].pct).toBe(87)
    // a version the composite does not name is not measured
    expect(rows[2].sc).toBeNull()
    expect(rows[2].pct).toBe(0)
  })

  it('marks the best row(s) — and only where a score exists', () => {
    const rows = armRows(view())
    expect(rows.map((r) => r.best)).toEqual([true, true, false]) // the tie keeps both

    const single = armRows(view({ composite: { ver_a: 0.4, ver_b: 0.9 } }))
    expect(single.map((r) => r.best)).toEqual([false, true, false])

    const none = armRows(view({ composite: {} }))
    expect(none.every((r) => r.best === false)).toBe(true)
  })
})

describe('heatRows', () => {
  it('one row per arm with 18 blank cells — nothing is invented', () => {
    const rows = heatRows(view())
    expect(rows.map((r) => r.name)).toEqual([
      'standard · ver_a',
      'standard · ver_b',
      'research-first · ver_c',
    ])
    for (const row of rows) {
      expect(row.cells).toHaveLength(18)
      for (const cell of row.cells) {
        expect(cell).toEqual({ state: 'blank', value: null, n: 0 })
      }
    }
  })
})
