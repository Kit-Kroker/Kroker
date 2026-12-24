// The Factory frame's reads (v14 §7, §7.1, §7.2; FR-FAC-007..010).
import type { components } from '../../api/generated/control-plane/schema'
import { whenText } from '../../shared/when'

type Pipeline = components['schemas']['Pipeline']
type PipelineDraft = components['schemas']['PipelineDraft']
type LastChange = NonNullable<Pipeline['last_change']>

const LABELS: Record<string, string> = {
  default: 'Standard',
  'default-research': 'Research first',
  seeded: 'Code only',
}

export function pipelineLabel(name: string): string {
  return LABELS[name] ?? name
}

// Real counts or nothing (FR-FAC-010); the wire names no time window.
export function usageLine(usage: Pipeline['usage']): string {
  const parts: string[] = []
  if (usage?.runs != null) parts.push(`${usage.runs} ${usage.runs === 1 ? 'run' : 'runs'}`)
  if (usage?.completed_percent != null) parts.push(`${usage.completed_percent}% completed`)
  return parts.join(' · ')
}

const POLICIES: Record<string, string> = {
  always_asks: 'always asks',
  asks_if_unsure: 'asks if unsure',
  never_asks: 'never asks',
}

export function draftLine(draft: Pick<PipelineDraft, 'change_count' | 'changes'>): string {
  const { changes, change_count: count } = draft
  const phrases = [
    ...changes.added_steps.map((step) => `added ${step.key}`),
    ...changes.steps_made_live.map((key) => `${key} live`),
    ...changes.removed_steps.map((key) => `removed ${key}`),
    ...changes.gate_policy_changes.map(
      (gate) => `${gate.step} gate → ${POLICIES[gate.policy] ?? gate.policy}`,
    ),
  ]
  return `${count} unpublished ${count === 1 ? 'change' : 'changes'}: ${phrases.join(' · ')}`
}

export function lastChangeLine(
  change: LastChange | null | undefined,
  savedBy: string | undefined,
  now: Date,
): { text: string; when: string } {
  if (!change) return { text: 'No changes yet', when: '' }
  const measured = change.measurement_state
    ? `measurement ${change.measurement_state}`
    : 'not measured'
  return {
    text: `version ${change.version}${savedBy ? ` saved by ${savedBy}` : ''}`,
    when: `${whenText(change.saved_at, now)} · ${measured}`,
  }
}

export function tabCount(items: unknown[], nextCursor: string | null | undefined): string {
  return nextCursor ? `${items.length}+` : String(items.length)
}
