import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { historyRows, newGraphError, startOptions } from './graphs.adapter'

// T1901 RED: the graphs screen's reads (v14 §5.4; FR-FAC-021, FR-FAC-010).
// Pure: historyRows joins the pipeline listing with each pipeline's versions
// into one newest-first history; startOptions names the modal's start
// points; newGraphError guards the name.

type Pipeline = components['schemas']['Pipeline']
type PipelineVersion = components['schemas']['PipelineVersion']

const SHA_A = '9f21c4d8b7a64e2f8d05a1c3e7b94f6a2d8c0e1b4a7f3d6e9c2b5a8f1d4e7c0b'
const SHA_B = '3e7b94f6a2d8c0e1b4a7f3d6e9c2b5a8f1d4e7c0b9f21c4d8b7a64e2f8d05a1c3'
const SHA_C = '7b2d5e8f1a4c7b0e3d6f9a2c5e8b1d4f7a0c3e6b9d2f5a8c1e4b7d0f3a6c9e2b'

const stages = (counts: number[]): Pipeline['stages'] =>
  (['understand', 'design', 'build', 'ship'] as const).slice(0, counts.length).map((stage, i) => ({
    stage,
    steps: Array.from({ length: counts[i] }, (_, n) => ({
      key: `${stage}_${n}`,
      who: 'builder' as const,
    })),
  }))

const pipeline = (id: string, name: string, steps: number[], live: string | null): Pipeline =>
  ({
    id,
    name,
    scope: 'instance',
    live: live ? { version: live, moved_at: '2026-01-15T09:00:00Z' } : null,
    stages: stages(steps),
  }) as Pipeline

const version = (overrides: Partial<PipelineVersion> & { id: string }): PipelineVersion =>
  ({
    content_sha: SHA_A,
    created_at: '2026-01-12T10:00:00Z',
    saved_by: 'Dana',
    pipeline: pipeline('def_standard', 'standard', [2, 1, 2, 1], 'ver_b'),
    live: false,
    ...overrides,
  }) as PipelineVersion

const PIPELINES = [
  pipeline('def_standard', 'standard', [2, 1, 2, 1], 'ver_b'),
  pipeline('def_code_only', 'code-only', [1, 1, 1], null),
]

const VERSIONS: Record<string, PipelineVersion[]> = {
  def_standard: [
    version({
      id: 'ver_a',
      content_sha: SHA_A,
      created_at: '2026-01-12T10:00:00Z',
      saved_by: 'Dana',
      usage: { runs: 128, completed_percent: 92.5 },
    }),
    version({
      id: 'ver_b',
      content_sha: SHA_B,
      created_at: '2026-01-15T09:00:00Z',
      saved_by: 'Tess',
      usage: { runs: 64, completed_percent: 50 },
    }),
  ],
  def_code_only: [
    version({
      id: 'ver_c',
      content_sha: SHA_C,
      created_at: '2026-01-10T08:00:00Z',
      saved_by: 'Tess',
      pipeline: pipeline('def_code_only', 'code-only', [1, 1, 1], null),
      live: true, // the wire says so; the listing's pointer is null and rules the row
    }),
  ],
}

describe('historyRows', () => {
  it('joins the listing with the versions, newest created_at first', () => {
    const rows = historyRows(PIPELINES, VERSIONS)
    expect(rows.map((r) => r.key)).toEqual([
      'def_standard:ver_b',
      'def_standard:ver_a',
      'def_code_only:ver_c',
    ])
    expect(rows[0]).toEqual({
      key: 'def_standard:ver_b',
      pipelineId: 'def_standard',
      versionId: 'ver_b',
      sha: SHA_B,
      shortSha: `${SHA_B.slice(0, 4)}…${SHA_B.slice(-4)}`,
      graph: 'standard',
      savedAt: '2026-01-15T09:00:00Z',
      by: 'Tess',
      runs: 64,
      completed: 50,
      live: true,
    })
  })

  it('the graph column is the listing pipeline’s name, not the version’s', () => {
    const rows = historyRows(PIPELINES, VERSIONS)
    expect(rows[0].graph).toBe('standard')
    expect(rows[2].graph).toBe('code-only')
  })

  it('the short sha keeps the first four and the last four characters', () => {
    const rows = historyRows(PIPELINES, VERSIONS)
    expect(rows[0].shortSha).toBe(`${SHA_B.slice(0, 4)}…${SHA_B.slice(-4)}`)
    expect(rows[1].shortSha).toBe(`${SHA_A.slice(0, 4)}…${SHA_A.slice(-4)}`)
  })

  it('live follows the listing’s pointer; usage without counts reads null', () => {
    const rows = historyRows(PIPELINES, VERSIONS)
    expect(rows.map((r) => r.live)).toEqual([true, false, false]) // ver_c's own flag is true; the listing pins nothing
    expect(rows[2].runs).toBeNull()
    expect(rows[2].completed).toBeNull()
    expect(rows[0].runs).toBe(64)
    expect(rows[1].completed).toBe(92.5)
  })

  it('an unknown pipeline id contributes nothing; empty inputs give no rows', () => {
    expect(historyRows(PIPELINES, { def_ghost: VERSIONS.def_standard })).toEqual([])
    expect(historyRows([], VERSIONS)).toEqual([])
  })
})

describe('startOptions', () => {
  it('starts with Blank, then one copy option per pipeline with its step count', () => {
    expect(startOptions(PIPELINES)).toEqual([
      { id: '', name: 'Blank', meta: 'an empty definition' },
      { id: 'def_standard', name: 'standard', meta: 'copy · 6 steps' },
      { id: 'def_code_only', name: 'code-only', meta: 'copy · 3 steps' },
    ])
  })

  it('one step reads singular', () => {
    const solo = [pipeline('def_solo', 'solo', [1], null)]
    expect(startOptions(solo)[1].meta).toBe('copy · 1 step')
  })
})

describe('newGraphError', () => {
  it('accepts an empty name and a good one', () => {
    expect(newGraphError('', PIPELINES)).toBeNull()
    expect(newGraphError('hotfix', PIPELINES)).toBeNull()
    expect(newGraphError('hot-fix-2', PIPELINES)).toBeNull()
  })

  it('refuses anything outside lowercase digits and hyphens', () => {
    expect(newGraphError('Hot Fix', PIPELINES)).toBe(
      'Lowercase letters, digits and hyphens; starts with a letter or digit.',
    )
    expect(newGraphError('-hotfix', PIPELINES)).toBe(
      'Lowercase letters, digits and hyphens; starts with a letter or digit.',
    )
    expect(newGraphError('hotfix_x', PIPELINES)).toBe(
      'Lowercase letters, digits and hyphens; starts with a letter or digit.',
    )
  })

  it('refuses a name the listing already carries', () => {
    expect(newGraphError('standard', PIPELINES)).toBe('A graph named standard already exists.')
    expect(newGraphError('code-only', PIPELINES)).toBe('A graph named code-only already exists.')
  })
})
