// What the Work screens say about a run, and where it stands on the board
// (v14 §4.1). Shared by the board's card and the table, so the two cannot
// disagree.

import type { components } from '../../api/generated/control-plane/schema'
import { resolveOpenEnum } from '../../shared/openEnum'

type RunCard = components['schemas']['RunCard']

export type BoardColumnId = 'swarms' | 'triage' | 'planning' | 'building' | 'reviewing' | 'closed'

export const SOURCE_LABELS: Readonly<Record<string, string>> = {
  console: 'Console',
  chat: 'Chat',
  cli: 'CLI',
  linear: 'Linear',
  github: 'GitHub',
  slack: 'Slack',
  sentry: 'Sentry',
  agent: 'Agent',
  benchmark: 'Benchmark',
  automation: 'Automation',
}

export const OUTCOME_LABELS: Readonly<Record<string, string>> = {
  running: 'running',
  queued: 'queued',
  completed: 'completed',
  failed: 'failed',
  rejected: 'rejected',
  escalated: 'escalated',
}

const CLOSED_OUTCOMES = new Set(['completed', 'failed', 'rejected', 'escalated'])

/** The source in words; one the build does not know shows as it came (FR-X-016). */
export function sourceLabel(source: string): string {
  return resolveOpenEnum(source, SOURCE_LABELS).label
}

/** The outcome in words; one the build does not know shows as it came (FR-X-016). */
export function outcomeLabel(outcome: string): string {
  return resolveOpenEnum(outcome, OUTCOME_LABELS).label
}

/** A run waits on a person when it is flagged for the caller or names someone it waits on. */
export function isWaiting(run: RunCard): boolean {
  return run.needs_me || run.waiting_on !== null
}

/** The cost as the lists write it; a run without a price says so (FR-X-018). */
export function costLabel(costUsd: number | null): string {
  return costUsd === null ? 'unpriced' : `$${costUsd.toFixed(2)}`
}

/** The board column a run has reached: closed runs and finished swarms first, then by stage. */
export function columnForRun(run: RunCard): BoardColumnId {
  if (CLOSED_OUTCOMES.has(run.outcome)) return 'closed'
  if (run.mode === 'swarm') return 'swarms'
  const stage = (run.where[0] ?? '').toLowerCase()
  if (
    stage.includes('review') ||
    stage.includes('qa') ||
    stage.includes('merge') ||
    stage.includes('deploy')
  ) {
    return 'reviewing'
  }
  if (stage.includes('code') || stage.includes('build')) return 'building'
  if (
    stage.includes('clarify') ||
    stage.includes('research') ||
    stage.includes('arch') ||
    stage.includes('plan')
  ) {
    return 'planning'
  }
  return 'triage'
}
