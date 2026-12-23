// The settings project pages' reads (v14 §§13, 13.1; FR-ID-012..015,
// FR-ID-020..024, FR-CON-004). Pure: no requests, no state.
import type { components } from '../../api/generated/control-plane/schema'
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
