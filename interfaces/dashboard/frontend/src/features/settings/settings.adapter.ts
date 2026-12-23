// The settings project pages' reads (v14 §§13, 13.1; FR-ID-012..015,
// FR-ID-020..024, FR-CON-004). Pure: no requests, no state.
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { resolveOpenEnum } from '../../shared/openEnum'

type Member = components['schemas']['Member']
type Mapping = components['schemas']['Deciders']['mappings'][number]
type Role = Member['role']

const ROLE_LABELS: Record<Role, string> = {
  owner: 'Owner',
  tech_lead: 'Tech lead',
  product_owner: 'Product owner',
  developer: 'Developer',
  designer: 'Designer',
  qa: 'QA',
  viewer: 'Viewer',
}

export const ROLES = Object.keys(ROLE_LABELS) as Role[]

export function roleLabel(role: string): string {
  return resolveOpenEnum(role, ROLE_LABELS).label
}

export function canManageProject(role: string | undefined): boolean {
  return role === 'owner' || role === 'tech_lead'
}

export function decidesFor(role: string, mappings: Mapping[]): string {
  const kinds = mappings.filter((m) => m.role === role).map((m) => m.decision_kind)
  return kinds.length > 0 ? kinds.join(', ') : '—'
}

export function personName(member: Member): string {
  return member.person.display_name ?? member.person.id
}

export function holders(role: string, members: Member[]): string[] {
  return members.filter((m) => m.role === role).map(personName)
}

export function initials(name: string): string {
  const words = name.trim().split(/\s+/)
  return words
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join('')
}

export type ResourceGroupId =
  'code' | 'work' | 'comms' | 'observe' | 'product' | 'support' | 'knowledge' | 'engine'

export const RESOURCE_GROUPS: { id: ResourceGroupId; label: string }[] = [
  { id: 'code', label: 'Code and delivery' },
  { id: 'work', label: 'Work and tickets' },
  { id: 'comms', label: 'People and notifications' },
  { id: 'observe', label: 'Observe and learn' },
  { id: 'product', label: 'Services your product uses' },
  { id: 'support', label: 'Customer support' },
  { id: 'knowledge', label: 'Knowledge and design' },
  { id: 'engine', label: 'Factory engine' },
]

// The contract's kind is an open slug; the group and the name are the
// console's (v14 §13.1). A kind not listed reads itself, under 'Other'.
const KINDS: Record<string, [ResourceGroupId, string]> = {
  github: ['code', 'GitHub'],
  gitlab: ['code', 'GitLab'],
  vercel: ['code', 'Vercel'],
  aws: ['code', 'AWS'],
  linear: ['work', 'Linear'],
  jira: ['work', 'Jira'],
  slack: ['comms', 'Slack'],
  teams: ['comms', 'Microsoft Teams'],
  email: ['comms', 'Email'],
  sentry: ['observe', 'Sentry'],
  posthog: ['observe', 'PostHog'],
  datadog: ['observe', 'Datadog'],
  stripe: ['product', 'Stripe'],
  sendgrid: ['product', 'SendGrid'],
  clerk: ['product', 'Clerk'],
  intercom: ['support', 'Intercom'],
  zendesk: ['support', 'Zendesk'],
  figma: ['knowledge', 'Figma'],
  notion: ['knowledge', 'Notion'],
  confluence: ['knowledge', 'Confluence'],
  models: ['engine', 'Model providers'],
  exa: ['engine', 'Exa'],
  hindsight: ['engine', 'Hindsight memory'],
}

function known(kind: string): [ResourceGroupId, string] | undefined {
  return Object.prototype.hasOwnProperty.call(KINDS, kind) ? KINDS[kind] : undefined
}

export function groupOf(kind: string): ResourceGroupId | 'other' {
  return known(kind)?.[0] ?? 'other'
}

export function kindName(kind: string): string {
  return known(kind)?.[1] ?? kind
}

// --- Agent access, Brain spaces and quotas (v14 §13.1; FR-CON-005,
// FR-BRN-014, FR-GW-020) ---

type Grant = components['schemas']['AccessGrant']
type Level = Grant['level']
type Permission = components['schemas']['RolePermission']
type Usage = DataPlaneComponents['schemas']['QuotaUsageItem']

export const ACCESS_TOOLS = ['github', 'linear', 'sentry', 'stripe', 'figma', 'slack']

export function accessTools(grants: Grant[]): string[] {
  return [...new Set([...ACCESS_TOOLS, ...grants.map((g) => g.tool)])]
}

export function accessRoles(grants: Grant[]): string[] {
  return [...new Set(grants.map((g) => g.agent_role))]
}

// A payment provider allows test mode only (FR-CON-005).
export function nextLevel(tool: string, level: Level): Level {
  const cycle: Level[] = tool === 'stripe' ? ['none', 'test'] : ['none', 'read', 'comment', 'write']
  const at = cycle.indexOf(level)
  return at < 0 ? 'none' : (cycle[(at + 1) % cycle.length] ?? 'none')
}

export function spaceAccess(p: Permission): 'write' | 'read' | '—' {
  if (p.write) return 'write'
  return p.read ? 'read' : '—'
}

export function nextSpaceAccess(p: Permission): Permission {
  if (p.write) return { read: false, write: false }
  return p.read ? { read: true, write: true } : { read: true, write: false }
}

// The contract's quota scope is '<counting unit>.<counter>' and an open set.
const QUOTAS: Record<string, { name: string; options: number[] }> = {
  'agent_session.claims_open': { name: 'Claims open at once', options: [2, 3, 5] },
  'agent_session.brain_writes_per_day': { name: 'Brain writes per day', options: [100, 200, 500] },
  'agent_session.tokens_per_day': {
    name: 'Tokens per day',
    options: [2_000_000, 5_000_000, 10_000_000],
  },
  'experiment.validation_runs_per_day': { name: 'Validation runs per day', options: [3, 6, 12] },
  'experiment.sandbox_minutes': { name: 'Sandbox minutes', options: [30, 60, 120] },
  'swarm.claims': { name: 'Claims', options: [20, 30, 60] },
  'swarm.budget_usd': { name: 'Budget', options: [20, 40, 80] },
  'project_day.hidden_set_runs': { name: 'Hidden-set runs', options: [1, 3, 5] },
  'project_day.brain_storage_mb': { name: 'Brain storage growth', options: [200, 500, 1000] },
}

const UNITS: Record<string, { label: string; usage: Usage['scope'] }> = {
  agent_session: { label: 'Per agent session', usage: 'session' },
  experiment: { label: 'Per experiment', usage: 'experiment' },
  swarm: { label: 'Per swarm', usage: 'swarm' },
  project_day: { label: 'Per day · project', usage: 'project' },
}

function quotaParts(scope: string): [string, string] {
  const dot = scope.indexOf('.')
  return dot < 0 ? ['', scope] : [scope.slice(0, dot), scope.slice(dot + 1)]
}

export function quotaLabel(scope: string): { scope: string; name: string } {
  const [unit, counter] = quotaParts(scope)
  return { scope: UNITS[unit]?.label ?? unit, name: QUOTAS[scope]?.name ?? counter }
}

export function quotaValue(scope: string, n: number): string {
  if (scope.endsWith('tokens_per_day')) {
    if (n >= 1_000_000) return `${n / 1_000_000}M`
    return n >= 1000 ? `${n / 1000}k` : String(n)
  }
  if (scope.endsWith('_usd')) return `$${n}`
  if (scope.endsWith('_mb')) return n >= 1000 ? `${n / 1000} GB` : `${n} MB`
  return String(n)
}

export function nextQuota(scope: string, n: number): number | null {
  const options = QUOTAS[scope]?.options
  if (!options) return null
  return options.find((o) => o > n) ?? options[0] ?? null
}

// Several sessions may hold a counter: the one closest to its cap is read.
export function quotaUsage(scope: string, usage: Usage[]): Usage | null {
  const [unit, counter] = quotaParts(scope)
  const matches = usage.filter(
    (u) =>
      u.scope === UNITS[unit]?.usage &&
      (counter === u.counter || counter.startsWith(`${u.counter}_`)),
  )
  return matches.sort((a, b) => b.used - a.used)[0] ?? null
}
