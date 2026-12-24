// The Brain reads (v14 §6.2; FR-BRN-001..008, FR-BRN-012).
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { parseUnifiedDiff } from './diffUtils'

type BrainSpace = components['schemas']['BrainSpace']
type Version = DataPlane['schemas']['Version']
type EditRow = DataPlane['schemas']['EditRow']

const ROLES = ['researcher', 'builder', 'reviewer', 'auditor', 'coordinator'] as const

export function spaceRule(space: BrainSpace): string {
  if (!space.protected) return 'Edits apply at once; any edit can be reverted on its own.'
  return ROLES.some((role) => space.role_permissions[role].write)
    ? 'Protected: reverting an edit here needs the Owner.'
    : 'Read-only to every agent. The Owner edits through a draft.'
}

export function roleRows(space: BrainSpace): Array<{ role: string; value: string }> {
  return ROLES.map((role) => {
    const { read, write } = space.role_permissions[role]
    return { role, value: write ? 'write' : read ? 'read' : '—' }
  })
}

// The wire carries the cap and no usage, so no bar and no 80% warning can be
// drawn (FR-X-018).
export function storageLine(capMb: number | null | undefined): string {
  return `use not measured · ${capMb == null ? 'no cap' : `cap ${capMb} MB`}`
}

export function authorTag(kind: string): string {
  if (kind === 'agent_session' || kind === 'agent') return 'agent'
  if (kind === 'kroker' || kind === 'system') return 'system'
  return kind
}

const two = (n: number) => String(n).padStart(2, '0')

export function whenText(iso: string, now: Date): string {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return 'not recorded'
  const clock = `${two(at.getHours())}:${two(at.getMinutes())}`
  if (at.toDateString() === now.toDateString()) return `today ${clock}`
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)
  if (at.toDateString() === yesterday.toDateString()) return `yesterday ${clock}`
  return `${at.toLocaleString('en-US', { month: 'short' })} ${at.getDate()} · ${clock}`
}

export function diffRows(diff: string | null): Array<{ kind: string; text: string }> {
  return parseUnifiedDiff(diff?.replace(/\n$/, '') ?? null).map((line) => ({
    kind: line.kind,
    text: decodeClassB(line.text),
  }))
}

// The wire flags a version, not a line: the flagged lines are the ones the
// flagged current version added.
export function bodyLines(
  body: string,
  current: Version | undefined,
): Array<{ text: string; flagged: boolean }> {
  const added = new Set(
    current?.flags.length
      ? diffRows(current.diff)
          .filter((row) => row.kind === 'add' && row.text.trim())
          .map((row) => row.text)
      : [],
  )
  return decodeClassB(body)
    .replace(/\n+$/, '')
    .split('\n')
    .map((text) => ({ text, flagged: added.has(text) }))
}

export function avatarKind(kind: string): 'person' | 'kroker' | 'agent' {
  if (kind === 'agent_session' || kind === 'agent') return 'agent'
  if (kind === 'kroker') return 'kroker'
  return 'person'
}

export function idempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

// Only an agent's edit is reverted from the list (v14 P:1704-1717); people
// revert each other from a document's history.
export function editView(row: EditRow, isOwner: boolean, now: Date) {
  const tag = authorTag(row.author.kind)
  const ask = row.document.space.protected && !isOwner
  return {
    who: row.author.display_name ?? row.author.id,
    tag,
    path: decodeClassB(row.document.path),
    version: `v${row.version.number}`,
    when: whenText(row.time, now),
    typeNote: row.type === 'edit' ? null : row.type,
    flagged: row.type.includes('flagged'),
    revertLabel: tag !== 'agent' ? null : ask ? 'Ask the Owner to revert' : 'Revert this edit',
  }
}
