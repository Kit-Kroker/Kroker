// The Graphs screen's reads (v14 §5.4; FR-FAC-010, FR-FAC-021).
import type { components } from '../../api/generated/control-plane/schema'

type Pipeline = components['schemas']['Pipeline']
type PipelineVersion = components['schemas']['PipelineVersion']

export interface HistoryRow {
  key: string
  pipelineId: string
  versionId: string
  sha: string
  shortSha: string
  graph: string
  savedAt: string
  by: string
  runs: number | null
  completed: number | null
  live: boolean
}

export interface StartOption {
  /** The pipeline to copy; '' starts blank. */
  id: string
  name: string
  meta: string
}

const short = (sha: string) => `${sha.slice(0, 4)}…${sha.slice(-4)}`

/** Every listed pipeline's versions, newest first. The listing's pointer says which is live. */
export function historyRows(
  pipelines: Pipeline[],
  versionsById: Record<string, PipelineVersion[]>,
): HistoryRow[] {
  return pipelines
    .flatMap((p) =>
      (versionsById[p.id] ?? []).map((v) => ({
        key: `${p.id}:${v.id}`,
        pipelineId: p.id,
        versionId: v.id,
        sha: v.content_sha,
        shortSha: short(v.content_sha),
        graph: p.name,
        savedAt: v.created_at,
        by: v.saved_by,
        runs: v.usage?.runs ?? null,
        completed: v.usage?.completed_percent ?? null,
        live: p.live?.version === v.id,
      })),
    )
    .sort((a, b) => b.savedAt.localeCompare(a.savedAt))
}

export function startOptions(pipelines: Pipeline[]): StartOption[] {
  return [
    { id: '', name: 'Blank', meta: 'an empty definition' },
    ...pipelines.map((p) => {
      const steps = p.stages.reduce((n, stage) => n + stage.steps.length, 0)
      return { id: p.id, name: p.name, meta: `copy · ${steps} ${steps === 1 ? 'step' : 'steps'}` }
    }),
  ]
}

/** The contract's name rule, and the uniqueness the server enforces. */
export function newGraphError(name: string, pipelines: Pipeline[]): string | null {
  if (!name) return null
  if (!/^[a-z0-9][a-z0-9-]*$/.test(name)) {
    return 'Lowercase letters, digits and hyphens; starts with a letter or digit.'
  }
  if (pipelines.some((p) => p.name === name)) return `A graph named ${name} already exists.`
  return null
}
