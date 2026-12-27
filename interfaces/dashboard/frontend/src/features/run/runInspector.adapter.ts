// T1803: where the run inspector's wire shapes meet what it shows
// (v14 §5.1; FR-RUN-002, FR-RUN-010).
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { decodeClassB } from '../../shared/classB'

type RunNode = components['schemas']['RunGraph']['nodes'][number]
type Task = DataPlane['schemas']['Task']
type SessionEvent = DataPlane['schemas']['SessionEvent']

export interface SessionRef {
  sessionId: string
  taskId: string
}

export type Who = 'tool' | 'agent' | 'hook' | 'system'

export interface EventLine {
  who: Who
  text: string
}

export type StatusTone = 'done' | 'running' | 'waiting' | 'failed' | 'idle'

const STATUS: Record<RunNode['status'], { label: string; glyph: string; tone: StatusTone }> = {
  done: { label: 'done', glyph: '✓', tone: 'done' },
  active: { label: 'running', glyph: '●', tone: 'running' },
  blocked: { label: 'waiting', glyph: '◉', tone: 'waiting' },
  failed: { label: 'failed', glyph: '✕', tone: 'failed' },
  pending: { label: 'not reached', glyph: '○', tone: 'idle' },
  skipped: { label: 'not reached', glyph: '○', tone: 'idle' },
}

// A status this console does not know is shown as the wire spells it.
export function statusView(status: RunNode['status']) {
  return STATUS[status] ?? { label: status, glyph: '○', tone: 'idle' as const }
}

export function isCodeNode(node: Pick<RunNode, 'id' | 'type'>): boolean {
  return node.id === 'code' || node.type === 'code'
}

export function defectNote(model: RunNode['model'] | undefined): string | null {
  if (!model) return null
  if (model.defect_note) return decodeClassB(model.defect_note)
  if (model.configured === model.answered) return null
  return `Configured ${model.configured} but ${model.answered} answered.`
}

// The contract names no session on a node: the one to show is the session
// that holds a task of the run (a live claim whose claimer is a ses_ id).
export function pickSession(tasks: Task[]): SessionRef | null {
  for (const task of tasks) {
    const claim = task.claim
    if (claim && claim.released_at === null && claim.claimer.startsWith('ses_')) {
      return { sessionId: claim.claimer, taskId: task.id }
    }
  }
  return null
}

const WHO: Record<SessionEvent['type'], Who> = {
  model_turn: 'agent',
  result: 'agent',
  tool_call: 'tool',
  file_write: 'tool',
  file_read: 'tool',
  command: 'tool',
  tool_result: 'tool',
  tool_denied: 'hook',
  tool_deferred: 'hook',
  compaction: 'system',
}

const PAYLOAD_KEYS = ['tool', 'target', 'command', 'path', 'rule', 'text'] as const

// null for a kind this console does not know (the wire's enum is open).
export function eventLine(event: SessionEvent): EventLine | null {
  if (!Object.prototype.hasOwnProperty.call(WHO, event.type)) return null
  const parts: string[] = []
  for (const key of PAYLOAD_KEYS) {
    const value = event.payload?.[key]
    if (typeof value === 'string' && value) {
      parts.push(key === 'text' ? decodeClassB(value) : value)
    }
  }
  return { who: WHO[event.type], text: parts.join(' · ') || event.type }
}

/** Whole hours until a lock's expiry, never below zero; null when it has none. */
export function lockHoursLeft(
  expiresAt: string | null | undefined,
  now = Date.now(),
): number | null {
  if (!expiresAt) return null
  return Math.max(0, Math.round((Date.parse(expiresAt) - now) / 3_600_000))
}
