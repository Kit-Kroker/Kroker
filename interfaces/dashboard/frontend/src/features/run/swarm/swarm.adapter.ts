// The swarm view's reads (v14 §5.5; FR-SWM-030..032).
import type { components } from '../../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../../api/generated/data-plane/schema'
import { decodeClassB } from '../../../shared/classB'

type SwarmRun = components['schemas']['SwarmRun']
type Criterion = SwarmRun['criteria'][number]
type Task = DataPlane['schemas']['Task']
type Decision = components['schemas']['Decision']

export type Tone = 'running' | 'waiting' | 'done' | 'failed' | 'muted'

const STATES: Record<SwarmRun['state'], [string, Tone]> = {
  starting: ['starting', 'running'],
  running: ['running', 'running'],
  waiting_on_you: ['waiting on you', 'waiting'],
  paused_on_brain_edit: ['paused on a Brain edit', 'waiting'],
  at_merge_gate: ['at the merge gate', 'waiting'],
  waiting_on_tech_lead: ['waiting on the Tech lead', 'waiting'],
  completed: ['completed', 'done'],
  merged: ['merged', 'done'],
}

// An ended run is never shown as running, whatever its last live state was.
const ENDED = ['failed', 'rejected', 'escalated']

export function swarmState(run: Pick<SwarmRun, 'state' | 'outcome'>): {
  label: string
  tone: Tone
} {
  if (ENDED.includes(run.outcome)) return { label: run.outcome, tone: 'failed' }
  const [label, tone] = Object.prototype.hasOwnProperty.call(STATES, run.state)
    ? STATES[run.state]
    : [run.state, 'muted' as const]
  return { label, tone }
}

function isVerified(c: Criterion): boolean {
  return c.verification === 'verified_by_kroker' || c.verification === 'verified_by_person'
}

export function criteriaLine(criteria: Criterion[]): string {
  return `${criteria.filter(isVerified).length} of ${criteria.length} criteria verified`
}

export function allVerified(criteria: Criterion[]): boolean {
  return criteria.length > 0 && criteria.every(isVerified)
}

export function agentCell(says: Criterion['agent_says']): { text: string; said: boolean } {
  return { text: `Agent says: ${says ?? 'nothing yet'}`, said: says === 'done' }
}

export function verifiedCell(criterion: Criterion): { text: string; tone: Tone } {
  switch (criterion.verification) {
    case 'verified_by_kroker':
      return { text: 'Verified by Kroker', tone: 'done' }
    case 'check_failed':
      return { text: 'Kroker: check failed', tone: 'failed' }
    case 'undecided':
      return { text: 'Checks could not decide · a person decides', tone: 'waiting' }
    case 'verified_by_person': {
      const who = criterion.verified_by?.display_name ?? criterion.verified_by?.id ?? 'person'
      return { text: `Verified by ${who} (person)`, tone: 'done' }
    }
    default:
      return { text: 'Not verified yet', tone: 'muted' }
  }
}

export function hoursText(hours: number): string {
  const total = Math.round(hours * 60)
  const h = Math.floor(total / 60)
  const m = total % 60
  if (h && m) return `${h}h ${m}m`
  return h ? `${h}h` : `${m}m`
}

export interface BoundTile {
  id: 'budget' | 'claims' | 'wall'
  label: string
  used: string
  cap: string
  pct: number
  warn: boolean
}

function share(used: number, cap: number): { pct: number; warn: boolean } {
  const ratio = cap > 0 ? used / cap : used > 0 ? 1 : 0
  return { pct: Math.max(0, Math.min(100, Math.round(ratio * 100))), warn: ratio > 0.85 }
}

export function boundTiles(b: SwarmRun['bounds']): BoundTile[] {
  const cap = Number.isInteger(b.budget_usd) ? String(b.budget_usd) : b.budget_usd.toFixed(2)
  return [
    {
      id: 'budget',
      label: 'Budget',
      used: `$${b.budget_used_usd.toFixed(2)}`,
      cap: `$${cap}`,
      ...share(b.budget_used_usd, b.budget_usd),
    },
    {
      id: 'claims',
      label: 'Claims',
      used: String(b.claims_used),
      cap: String(b.max_claims),
      ...share(b.claims_used, b.max_claims),
    },
    {
      id: 'wall',
      label: 'Wall-clock',
      used: hoursText(b.wall_clock_used_h),
      cap: hoursText(b.wall_clock_h),
      ...share(b.wall_clock_used_h, b.wall_clock_h),
    },
  ]
}

export function clockText(iso: string): string {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return 'not recorded'
  const two = (n: number) => String(n).padStart(2, '0')
  return `${two(at.getHours())}:${two(at.getMinutes())}`
}

export interface TaskCard {
  id: string
  title: string
  claimant: string
  lease: string | null
  evidence: string | null
  note: string | null
  noteTone: Tone
  diverged: boolean
}

function leaseText(claim: Task['claim']): string | null {
  if (!claim) return null
  return claim.released_at ? 'claim released' : `lease until ${clockText(claim.lease_expires_at)}`
}

// The wire carries no evidence and no Kroker note, so where v14 draws them the
// card says they are not recorded (FR-X-018).
export function taskCard(task: Task): TaskCard {
  const judged = task.status === 'verified' || task.status === 'rejected'
  return {
    id: task.id,
    title: decodeClassB(task.title),
    claimant: task.claim?.claimer ?? 'unclaimed',
    lease: leaseText(task.claim),
    evidence: judged || task.status === 'evidence_posted' ? 'evidence: not recorded' : null,
    note: judged ? 'Kroker note: not recorded' : null,
    noteTone: task.status === 'verified' ? 'done' : task.status === 'rejected' ? 'failed' : 'muted',
    diverged: task.diverged,
  }
}

const GLYPH_TONES: Record<string, Tone> = {
  '■': 'done',
  '✕': 'failed',
  '◉': 'waiting',
  '✎': 'running',
}

export function glyphTone(glyph: string): Tone {
  return GLYPH_TONES[glyph] ?? 'muted'
}

export function principalKind(id: string): 'person' | 'agent' | 'kroker' | 'unknown' {
  if (id === 'kroker') return 'kroker'
  if (id.startsWith('usr_')) return 'person'
  return id.startsWith('ses_') ? 'agent' : 'unknown'
}

// The contract does not name the approving answer. The catalogue lists it
// first, so a first answer that needs text or refuses is never taken for it.
export function mergeAnswer(
  decisions: Decision[],
  runId: string,
): { decision: Decision; answerId: string } | null {
  for (const decision of decisions) {
    if (decision.kind !== 'gate.merge' || decision.state !== 'open') continue
    if (decision.run_id !== runId) continue
    const first = decision.answers[0]
    if (first && !first.requires_text && !/^(Reject|Deny|Stop)/.test(first.label)) {
      return { decision, answerId: first.id }
    }
  }
  return null
}
