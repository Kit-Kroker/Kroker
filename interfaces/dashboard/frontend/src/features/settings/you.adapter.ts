// The You pages' reads (v14 §§13.3, 16.4; FR-ID-033, FR-ID-051). The remote MCP
// server is planned, so the commands name a placeholder host.
import type { components } from '../../api/generated/control-plane/schema'

type Pat = components['schemas']['Pat']

export type McpClient = 'claude' | 'codex' | 'cursor'

export const MCP_CLIENTS: { id: McpClient; label: string }[] = [
  { id: 'claude', label: 'Claude Code' },
  { id: 'codex', label: 'Codex' },
  { id: 'cursor', label: 'Cursor' },
]

const URL = 'https://<your-kroker-host>/mcp'

export function mcpCommand(client: McpClient): string {
  if (client === 'codex') return `# ~/.codex/config.toml\n[mcp_servers.kroker]\nurl = "${URL}"`
  if (client === 'cursor') {
    return `// .cursor/mcp.json\n{ "mcpServers": { "kroker": { "url": "${URL}" } } }`
  }
  return `claude mcp add --transport http kroker ${URL}`
}

export const MCP_TOOLS: { name: string; planned: boolean }[] = [
  ...[
    'list_runs',
    'get_run',
    'follow',
    'inbox',
    'list_projects',
    'get_project',
    'list_tasks',
    'project_events',
    'read_artifact',
    'start_run',
    'answer_question',
    'decide_gate',
  ].map((name) => ({ name, planned: false })),
  { name: 'pull_task', planned: true },
  { name: 'push_task', planned: true },
]

export function day(iso: string): string {
  return iso.slice(0, 10)
}

export function scopeText(
  ids: string[],
  memberships: { project: { id: string; name: string } }[],
): string {
  return ids
    .map((id) => memberships.find((m) => m.project.id === id)?.project.name ?? id)
    .join(', ')
}

export function lastUsed(pat: Pat): string {
  return pat.last_used_at ? `used ${day(pat.last_used_at)}` : 'never used'
}

export function expiry(pat: Pat, now: Date): string {
  const word = new Date(pat.expires_at) <= now ? 'expired' : 'expires'
  return `${word} ${day(pat.expires_at)}`
}

export function defaultExpiry(now: Date): string {
  return day(new Date(now.getTime() + 90 * 24 * 60 * 60 * 1000).toISOString())
}
