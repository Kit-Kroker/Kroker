// What the Run screens say about a run's state, and the outcomes the rail's
// legend lists (v14 §5.1; FR-RUN-001). One copy for the page bar, the rail and
// the surfaces to come.

import type { components } from '../../api/generated/control-plane/schema'

export { costLabel } from '../../shared/cost'

type ChainRun = components['schemas']['ChainRun']

export type Run = components['schemas']['Run']
export type RunState = ChainRun['state']
export type Decision = components['schemas']['Decision']

export type Tone =
  'is-running' | 'is-waiting' | 'is-done' | 'is-idle' | 'is-queued' | 'is-failed' | ''

const STATE_TEXT: Readonly<Record<string, string>> = {
  running: 'running',
  waiting_on_you: 'waiting on you',
  paused_on_brain_edit: 'paused on a Brain edit',
  at_merge_gate: 'at the merge gate',
  waiting_on_tech_lead: 'waiting on the Tech lead',
  completed: 'completed',
  merged: 'merged',
  starting: 'starting',
}

const WAITING = new Set([
  'waiting_on_you',
  'paused_on_brain_edit',
  'at_merge_gate',
  'waiting_on_tech_lead',
])

/** The state in the spec's words; one the build does not know shows as it came (FR-X-016). */
export function stateText(state: string): string {
  return STATE_TEXT[state] ?? state
}

/** The colour class of a state; a state the build does not know carries none. */
export function stateTone(state: string): Tone {
  if (state === 'running') return 'is-running'
  if (WAITING.has(state)) return 'is-waiting'
  if (state === 'completed' || state === 'merged') return 'is-done'
  if (state === 'starting') return 'is-idle'
  return ''
}

/** The same words with a first capital, as the rail's pill writes them (P:5502). */
export function capitalise(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text
}

export const OUTCOME_LEGEND: ReadonlyArray<{ outcome: string; tone: Tone }> = [
  { outcome: 'completed', tone: 'is-done' },
  { outcome: 'running', tone: 'is-running' },
  { outcome: 'queued', tone: 'is-queued' },
  { outcome: 'escalated', tone: 'is-waiting' },
  { outcome: 'failed', tone: 'is-failed' },
  { outcome: 'rejected', tone: 'is-failed' },
]
