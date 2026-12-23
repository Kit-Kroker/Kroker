// The company pages' reads (v14 §§13.2, 16.4; FR-CON-001..003, FR-CON-010..013,
// FR-ID-060/061). What the contract does not carry is not made up.
import type { components } from '../../api/generated/control-plane/schema'
import { RESOURCE_GROUPS, groupOf, kindName, type ResourceGroupId } from './settings.adapter'

type Connection = components['schemas']['Connection']
type Money = components['schemas']['Money']
type SourceKind = components['schemas']['ModelSource']['kind']

export const INTEGRATION_KINDS = [
  'github',
  'gitlab',
  'vercel',
  'aws',
  'linear',
  'jira',
  'slack',
  'teams',
  'email',
  'sentry',
  'posthog',
  'datadog',
  'stripe',
  'sendgrid',
  'clerk',
  'intercom',
  'zendesk',
  'figma',
  'notion',
  'confluence',
  'exa',
  'hindsight',
]

const GROUP_DESCS: Record<ResourceGroupId, string> = {
  code: 'Where the factory builds and ships',
  work: 'Where work comes from and where status goes back',
  comms: 'Where people answer gates and questions',
  observe: 'Signals after deploy: errors, product metrics',
  product: 'Agents get test mode only; live keys stay in hosting',
  support: 'Complaints become work items through triage',
  knowledge: 'Context for clarify, architect and design review',
  engine: 'Models, research and memory · platform engineers',
}

export interface IntegrationCard {
  kind: string
  name: string
  connection: Connection | null
}

export interface IntegrationGroup {
  id: ResourceGroupId | 'other'
  label: string
  desc: string
  cards: IntegrationCard[]
}

// `complete`: the whole list was read. Only then does a kind with no connection
// read as not connected.
export function integrationGroups(
  connections: Connection[],
  complete: boolean,
): IntegrationGroup[] {
  const cardsOf = (id: ResourceGroupId | 'other'): IntegrationCard[] => {
    const bound = connections
      .filter((c) => groupOf(c.kind) === id)
      .map((c) => ({ kind: c.kind, name: kindName(c.kind), connection: c as Connection | null }))
    if (!complete) return bound
    const free = INTEGRATION_KINDS.filter(
      (kind) => groupOf(kind) === id && !connections.some((c) => c.kind === kind),
    ).map((kind) => ({ kind, name: kindName(kind), connection: null }))
    return [...bound, ...free]
  }
  const groups: IntegrationGroup[] = RESOURCE_GROUPS.map((g) => ({
    id: g.id,
    label: g.label,
    desc: GROUP_DESCS[g.id],
    cards: cardsOf(g.id),
  }))
  const other = cardsOf('other')
  if (other.length) groups.push({ id: 'other', label: 'Other', desc: '', cards: other })
  return groups
}

export function statusOf(connection: Connection | null): {
  text: string
  tone: 'done' | 'waiting' | 'muted'
  action: 'Manage' | 'Fix' | 'Connect'
} {
  if (connection?.status === 'connected') {
    return { text: 'Connected', tone: 'done', action: 'Manage' }
  }
  if (connection?.status === 'needs_attention') {
    return { text: 'Needs attention', tone: 'waiting', action: 'Fix' }
  }
  return { text: 'Not connected', tone: 'muted', action: 'Connect' }
}

export function projectCount(n: number): string {
  return `${n} project${n === 1 ? '' : 's'}`
}

export function connectionMeta(
  connection: Connection,
  people: { id: string; display_name: string }[],
): string {
  const by = people.find((p) => p.id === connection.connected_by)?.display_name
  return `by ${by ?? connection.connected_by} · ${projectCount(connection.projects.length)}`
}

export function money({ amount, currency }: Money): string {
  if (currency !== 'USD') return `${amount} ${currency}`
  const digits = Number.isInteger(amount) ? 0 : 2
  return `$${amount.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: 2,
  })}`
}

const SOURCE_KINDS: Record<SourceKind, string> = {
  api_key: 'API key',
  coding_plan: 'Coding plan',
  cloud_iam_role: 'Cloud IAM role · no stored secret',
  company_gateway: 'Company gateway',
}

export function sourceKind(kind: string): string {
  return SOURCE_KINDS[kind as SourceKind] ?? kind
}

export function providerNote(kind: SourceKind): string {
  if (kind === 'cloud_iam_role') {
    return 'Best option: nothing secret is stored. Kroker assumes the role per run and your cloud keeps the data and the bill.'
  }
  if (kind === 'company_gateway') {
    return 'Your gateway keeps the provider keys; Kroker only gets a token for the gateway.'
  }
  return 'Use a project key with a spend limit on the provider side. It is stored in the data plane only and shown masked.'
}

export function budgetPct(used: number, cap: number): number {
  if (cap <= 0) return used > 0 ? 100 : 0
  return Math.max(0, Math.min(100, Math.round((used / cap) * 100)))
}

/** Data, plane, store, content class (v14 §16.4; concept §6.1, §6.3). */
export const DATA_ROWS: [string, 'Control' | 'Data', string, string][] = [
  ['People, projects, roles', 'Control', 'Postgres (control)', 'Metadata'],
  ['Chats and Kroker cards', 'Control', 'Postgres (control)', 'Content · chat'],
  ['Pipeline and agent config', 'Control', 'Postgres (control)', 'Config'],
  ['Decisions and who decided', 'Control', 'Postgres (control)', 'Metadata'],
  ['Run read model (status, cost, timings)', 'Control', 'Postgres (control)', 'Metadata'],
  ['Code, worktrees, sandboxes', 'Data', 'Worker pools', 'Content · code'],
  ['Artifacts (claim-check)', 'Data', 'Object storage', 'Content · artifacts'],
  ['Company Brain', 'Data', 'Brain service', 'Content · documents'],
  ['Hindsight memory banks', 'Data', 'Memory service', 'Content · derived'],
  ['Lab registry, hidden set', 'Data', 'Lab registry (system zone)', 'Content · evaluation'],
  ['Provider keys, tokens', 'Data', 'Secret store', 'Secret'],
]
