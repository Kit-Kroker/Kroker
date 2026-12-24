// Factory → Connected agents reads (v14 §8.5; FR-GW-002, FR-GW-015..017).
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { whenText } from '../../shared/when'

type AgentConnection = components['schemas']['AgentConnection']
type QuotaUsageItem = DataPlane['schemas']['QuotaUsageItem']

export type AgentClient = AgentConnection['client']
export type AgentRole = AgentConnection['role']

export const CLIENT_LABELS: Record<AgentClient, string> = {
  claude_code: 'Claude Code',
  codex_cli: 'Codex CLI',
  cursor: 'Cursor',
  mcp_client: 'Any MCP client',
}

// The family a client is assumed to run; the person can correct it, and the
// gateway records it as declared (FR-GW-012).
export const CLIENT_FAMILY: Record<AgentClient, string> = {
  claude_code: 'claude',
  codex_cli: 'gpt',
  cursor: '',
  mcp_client: '',
}

// The role's tools before a session exists (FR-GW-002); a session shows the
// tools the server granted.
export const ROLE_TOOLS: Record<AgentRole, string[]> = {
  researcher: [
    'board.read',
    'brain.read',
    'brain.write (How-tos, Hypotheses, Discussions)',
    'board.claim',
    'board.release',
    'board.evidence',
    'lab.propose',
    'lab.submit',
    'sandbox.run',
    'archive.read',
  ],
  builder: [
    'board.read',
    'brain.read',
    'brain.write (How-tos, Discussions)',
    'board.claim',
    'board.release',
    'board.evidence',
    'repo.write (own branch)',
    'tests.run',
    'sandbox.run',
  ],
  reviewer: [
    'board.read',
    'brain.read',
    'brain.write (Discussions)',
    'board.claim (review tasks)',
    'board.release',
    'review.comment',
    'lab.compare (not own)',
  ],
  auditor: [
    'board.read',
    'brain.read',
    'brain.write (Discussions)',
    'metrics.read',
    'activity.read',
    'lab.flag (proposal only)',
  ],
  coordinator: [
    'board.read',
    'brain.read',
    'brain.write (Digests)',
    'board.create_task',
    'archive.read',
  ],
}

const STATE_LABELS: Record<string, string> = {
  live: 'live',
  waiting_for_first_call: 'waiting for the first call',
  ended: 'ended',
  revoked: 'revoked',
}

export function sessionView(session: AgentConnection, names: Map<string, string>, now: Date) {
  const who =
    names.get(session.on_behalf_of) ??
    (session.on_behalf_of === session.project.id ? session.project.name : session.on_behalf_of)
  return {
    id: session.id,
    client: CLIENT_LABELS[session.client] ?? session.client,
    zone: session.internal ? 'Internal' : 'External',
    behalf: `on behalf of ${who}`,
    where: `${session.project.name} · since ${whenText(session.created_at, now)}`,
    role: session.role,
    family: `family ${session.model_family}${session.family_verified ? '' : ' (declared)'}`,
    tools: session.tools.join(' · ') || 'no tools granted',
    state: STATE_LABELS[session.state] ?? session.state,
    off: session.state === 'revoked' || session.state === 'ended',
    canRevoke: session.state === 'live' || session.state === 'waiting_for_first_call',
  }
}

const COUNTERS: Record<string, string> = {
  claims_open: 'claims',
  brain_writes: 'Brain writes',
  test_runs: 'test runs',
  validation_runs: 'validation runs',
  tokens: 'tokens',
}

function short(n: number): string {
  if (n >= 1_000_000) return `${+(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${+(n / 1_000).toFixed(1)}k`
  return String(n)
}

export function quotaRows(items: QuotaUsageItem[], sessionId: string) {
  return items
    .filter((item) => item.scope === 'session' && item.scope_id === sessionId)
    .map((item) => {
      const limit = item.limit
      const ratio = limit == null ? 0 : limit > 0 ? Math.min(1, item.used / limit) : 1
      return {
        key: item.counter,
        label: COUNTERS[item.counter] ?? item.counter.split('_').join(' '),
        text:
          limit == null ? `${short(item.used)} · no cap` : `${short(item.used)} / ${short(limit)}`,
        ratio,
        level: ratio >= 1 ? 'full' : ratio >= 0.8 ? 'warn' : 'ok',
      }
    })
}
