// Sidebar chat rows (FR-SH-003/004): a thread carries no status of its own,
// so it is joined to its run.
import type { SidebarChatItem } from '@kroker/ui'
import type { components } from '../api/generated/control-plane/schema'
import { decodeClassB } from '../shared/classB'

type Thread = components['schemas']['Thread']
type RunCard = components['schemas']['RunCard']

export interface ChatRowContext {
  /** Thread ids the caller pinned in their preferences. */
  pinned: Set<string>
  activeId: string | null
  now: Date
}

// An open set (FR-WRK-005): anything else is shown and kept open.
const CLOSED = new Set(['completed', 'failed', 'rejected', 'escalated'])

function ageOf(since: string, now: Date): string {
  const seconds = (now.getTime() - Date.parse(since)) / 1000
  if (!(seconds >= 60)) return 'now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`
  return `${Math.floor(seconds / 86400)}d`
}

function rowOf(thread: Thread, run: RunCard | undefined, ctx: ChatRowContext) {
  const needsYou = run?.needs_me ?? false
  const waiting = run?.outcome === 'running' && (needsYou || run.waiting_on !== null)
  const status = !run ? 'chat' : waiting ? 'waiting' : run.outcome
  const since = run
    ? (run.ended_at ?? run.started_at)
    : (thread.last_message_at ?? thread.created_at)
  const label = needsYou
    ? 'waiting on you'
    : waiting
      ? `waiting on ${run?.waiting_on}`
      : run?.outcome
  const summary = [run?.source ?? 'chat', label, ageOf(since, ctx.now)].filter(Boolean).join(' · ')
  const item: SidebarChatItem = {
    id: thread.id,
    title: decodeClassB(thread.title ?? 'Untitled chat'),
    subtitle: summary,
    tooltip: summary,
    status,
    mode: run?.mode,
    needsYou,
    closed: !needsYou && CLOSED.has(status),
    pinned: thread.pinned || ctx.pinned.has(thread.id),
    active: ctx.activeId === thread.id,
  }
  return { item, since: Date.parse(since) }
}

/** Needs-me first, then the most recent. */
export function chatRows(
  threads: Thread[],
  runs: Record<string, RunCard>,
  ctx: ChatRowContext,
): SidebarChatItem[] {
  return threads
    .map((thread) => rowOf(thread, thread.run_id ? runs[thread.run_id] : undefined, ctx))
    .sort((a, b) => Number(b.item.needsYou) - Number(a.item.needsYou) || b.since - a.since)
    .map((row) => row.item)
}
