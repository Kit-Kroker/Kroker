// The Lab registry's words and numbers (v14 §17, §17.1).
import type { components } from '../../api/generated/data-plane/schema'

export type ExperimentSummary = components['schemas']['ExperimentSummary']
export type Experiment = components['schemas']['Experiment']
export type Finalist = components['schemas']['Finalist']
export type Status = ExperimentSummary['status']
type Hidden = components['schemas']['HiddenNumber'] | undefined

export const STATUSES: Status[] = [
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
]

export function statusTone(status: Status): string {
  if (status === 'scored') return 'done'
  if (status === 'finalist' || status === 'approved') return 'waiting'
  if (status === 'flagged' || status === 'rejected') return 'failed'
  if (status === 'evaluated') return 'running'
  if (status === 'archived') return 'muted'
  return 'plain'
}

/** "x-118 - retrieve the checklist" is the short id x-118 and its title. */
export function splitChange(change: string, id: string): { short: string; title: string } {
  const match = /^(x-\d+)\s+-\s+(.+)$/.exec(change)
  return match ? { short: match[1], title: match[2] } : { short: id, title: change }
}

export function stageCounts(experiments: ExperimentSummary[]): { status: Status; count: number }[] {
  return STATUSES.map((status) => ({
    status,
    count: experiments.filter((e) => e.status === status).length,
  })).filter((s) => s.count > 0)
}

export function hiddenText(value: Hidden, agentView: boolean): string {
  if (agentView || value === 'hidden') return 'hidden'
  return typeof value === 'number' ? value.toFixed(2) : '—'
}

export function gapText(value: Hidden, agentView: boolean): string {
  return !agentView && typeof value === 'number' ? value.toFixed(2) : '—'
}

export function gapHigh(value: Hidden, agentView: boolean): boolean {
  return !agentView && typeof value === 'number' && value > 0.08
}

export function score(value: number | null | undefined): string {
  return typeof value === 'number' ? value.toFixed(2) : '—'
}

export function cost(value: number | null | undefined): string {
  return typeof value === 'number' ? `$${value.toFixed(2)}` : '—'
}

export function duration(ms: number | null | undefined): string {
  if (typeof ms !== 'number') return '—'
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
}

export interface Ancestor {
  id: string
  short: string
  title: string
  validation: number | null | undefined
}

/** The experiment and its parents, child first; a cycle or a gap ends it. */
export function lineage(id: string, experiments: ExperimentSummary[]): Ancestor[] {
  const byId = new Map(experiments.map((e) => [e.id, e]))
  const seen = new Set<string>()
  const chain: Ancestor[] = []
  let at = byId.get(id)
  while (at && !seen.has(at.id)) {
    seen.add(at.id)
    chain.push({ id: at.id, ...splitChange(at.change, at.id), validation: at.validation })
    at = at.parent ? byId.get(at.parent) : undefined
  }
  return chain
}

export function finalistLine(finalists: Finalist[]): string | null {
  const names = finalists
    .filter((f) => f.approval !== 'approved')
    .map((f) => splitChange(f.experiment.change, f.experiment.id).short)
  if (names.length === 0) return null
  const last = names[names.length - 1]
  const list = names.length === 1 ? last : `${names.slice(0, -1).join(', ')} and ${last}`
  const lead = names.length === 1 ? '1 finalist waits' : `${names.length} finalists wait`
  return `${lead} on the DRI today: ${list}.`
}

export function writerName(writer: string, people: Map<string, string>): string {
  return writer.startsWith('sys_') ? 'Kroker' : (people.get(writer) ?? writer)
}
