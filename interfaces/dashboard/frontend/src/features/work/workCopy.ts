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

export const DASH = '—'

/** Who started the run: the display name, or the id when there is none. */
export function ownerLabel(run: RunCard): string {
  return run.started_by.display_name ?? run.started_by.id
}

/** The graph's shipped name, else its digest's first seven characters (as the run view writes it), else a dash. */
export function graphLabel(run: RunCard): string {
  if (run.graph_name !== null) return run.graph_name
  return run.graph_sha !== null ? run.graph_sha.slice(0, 7) : DASH
}

/** How the item stands: a waiting one says whom it waits on; the rest their outcome. */
export function outcomeText(run: RunCard): string {
  if (isWaiting(run)) return run.needs_me ? 'waiting on you' : `waiting on ${run.waiting_on}`
  return outcomeLabel(run.outcome)
}

export type OutcomeTone = 'is-waiting' | 'is-running' | 'is-done' | 'is-failed' | 'is-queued' | ''

/** The colour class of the outcome line; an outcome the build does not know carries none. */
export function outcomeTone(run: RunCard): OutcomeTone {
  if (isWaiting(run) || run.outcome === 'escalated') return 'is-waiting'
  if (run.outcome === 'completed') return 'is-done'
  if (run.outcome === 'failed' || run.outcome === 'rejected') return 'is-failed'
  if (run.outcome === 'queued') return 'is-queued'
  if (run.outcome === 'running') return 'is-running'
  return ''
}

/** Only a queued run's dot is hollow. */
export function hasHollowDot(run: RunCard): boolean {
  return run.outcome === 'queued' && !isWaiting(run)
}

/** Where it is: a swarm says how far its criteria, roster and claims are; a chain names its nodes. */
export function whereText(run: RunCard): string {
  if (run.mode === 'swarm') {
    return `criteria ${run.criteria_verified}/${run.criteria_total} · ${run.agents_active} agents · claims ${run.claims_used}/${run.claims_max}`
  }
  return run.where.join(' · ')
}

/** The way in follows the item: a person it waits on decides; a swarm opens its swarm view; anything else opens its chat. */
export function openLabel(run: RunCard): string {
  if (run.needs_me) return 'Decide'
  return run.mode === 'swarm' ? 'Open swarm' : 'Open chat'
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
