// The Compare screen's read (v14 §5.4; FR-FAC-021).
import type { components } from '../../api/generated/control-plane/schema'

type CompareView = components['schemas']['CompareView']

/** The heatmap's columns: CANONICAL_STAGES of src/sdlc/benchmarks/heatmap.py. */
export const CANONICAL_STAGES = [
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
]

export interface ArmRow {
  key: string
  graph: string
  version: string
  /** The SC composite; null when the read does not name this version. */
  sc: number | null
  pct: number
  best: boolean
}

export function armRows(view: CompareView): ArmRow[] {
  const scores = view.arms.map((a) => view.composite?.[a.version] ?? null)
  const top = Math.max(...scores.filter((s): s is number => s !== null))
  return view.arms.map((a, i) => {
    const sc = scores[i]
    return {
      key: `${a.graph}:${a.version}`,
      graph: a.graph,
      version: a.version,
      sc,
      pct: sc === null ? 0 : Math.round(sc * 100),
      best: sc !== null && sc === top,
    }
  })
}

/** The contract carries no per-stage figures, so every cell is blank. */
export function heatRows(view: CompareView) {
  return view.arms.map((a) => ({
    name: `${a.graph} · ${a.version}`,
    cells: CANONICAL_STAGES.map(() => ({ state: 'blank' as const, value: null, n: 0 })),
  }))
}
