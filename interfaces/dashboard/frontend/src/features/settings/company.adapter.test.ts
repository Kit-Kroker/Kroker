import { describe, expect, it } from 'vitest'
import {
  DATA_ROWS,
  INTEGRATION_KINDS,
  budgetPct,
  connectionMeta,
  integrationGroups,
  money,
  providerNote,
  sourceKind,
  statusOf,
} from './company.adapter'

// T1908 RED: the company pages' reads (v14 §§13.2, 16.4; FR-CON-001..003,
// FR-CON-010..013, FR-ID-060/061, FR-X-018). Pure: the integrations group
// into the eight cards, connections read their status and meta, money and
// the budget read into words, and the data table is the prototype's eleven.

const connection = (over: Record<string, unknown>) =>
  ({
    id: 'con_x',
    kind: 'github',
    scopes: ['repo'],
    egress_host: 'github.com',
    secret_ref: 'ref/x',
    status: 'connected',
    detail: 'Connected',
    connected_by: 'usr_tess',
    projects: [{ id: 'prj_billing', name: 'Billing' }],
    etag: '"c1"',
    ...over,
  }) as never

describe('INTEGRATION_KINDS', () => {
  it('the catalogue kinds of kindName/groupOf, except models', () => {
    expect(INTEGRATION_KINDS).toEqual([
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
    ])
    expect(INTEGRATION_KINDS).not.toContain('models')
  })
})

describe('integrationGroups', () => {
  const connections = [
    connection({ id: 'con_gh', kind: 'github' }),
    connection({ id: 'con_slack', kind: 'slack', status: 'needs_attention' }),
    connection({ id: 'con_mystery', kind: 'buildkite', status: 'not_connected' }),
    connection({ id: 'con_models', kind: 'models' }),
  ]

  it('the eight groups in order with their descriptions', () => {
    const groups = integrationGroups(connections, false)
    expect(groups.map((g) => g.id)).toEqual([
      'code',
      'work',
      'comms',
      'observe',
      'product',
      'support',
      'knowledge',
      'engine',
      'other',
    ])
    expect(groups[0].desc).toBe('Where the factory builds and ships')
    expect(groups[1].desc).toBe('Where work comes from and where status goes back')
    expect(groups[2].desc).toBe('Where people answer gates and questions')
    expect(groups[3].desc).toBe('Signals after deploy: errors, product metrics')
    expect(groups[4].desc).toBe('Agents get test mode only; live keys stay in hosting')
    expect(groups[5].desc).toBe('Complaints become work items through triage')
    expect(groups[6].desc).toBe('Context for clarify, architect and design review')
    expect(groups[7].desc).toBe('Models, research and memory · platform engineers')
  })

  it('incomplete lists only the connections; a models connection shows like any other', () => {
    const groups = integrationGroups(connections, false)
    const code = groups.find((g) => g.id === 'code')!
    expect(code.cards).toEqual([{ kind: 'github', name: 'GitHub', connection: connections[0] }])
    const engine = groups.find((g) => g.id === 'engine')!
    expect(engine.cards).toEqual([
      { kind: 'models', name: 'Model providers', connection: connections[3] },
    ])
    const other = groups.find((g) => g.id === 'other')!
    expect(other).toEqual({
      id: 'other',
      label: 'Other',
      desc: '',
      cards: [{ kind: 'buildkite', name: 'buildkite', connection: connections[2] }],
    })
  })

  it('complete adds a null-connection card per unbound catalogue kind', () => {
    const groups = integrationGroups(connections, true)
    const code = groups.find((g) => g.id === 'code')!
    expect(code.cards.map((c) => c.kind)).toEqual(['github', 'gitlab', 'vercel', 'aws'])
    expect(code.cards[0].connection).not.toBeNull()
    expect(code.cards[1]).toEqual({ kind: 'gitlab', name: 'GitLab', connection: null })
    // the engine catalogue is exa and hindsight: models never appears as a card
    const engine = groups.find((g) => g.id === 'engine')!
    expect(engine.cards.map((c) => c.kind)).toEqual(['models', 'exa', 'hindsight'])
    // no other group: buildkite sits there only when its connection exists
    expect(groups.find((g) => g.id === 'other')).toBeDefined()
  })
})

describe('statusOf', () => {
  it('the three statuses read text, tone and action; null reads not connected', () => {
    expect(statusOf(connection({ status: 'connected' }))).toEqual({
      text: 'Connected',
      tone: 'done',
      action: 'Manage',
    })
    expect(statusOf(connection({ status: 'needs_attention' }))).toEqual({
      text: 'Needs attention',
      tone: 'waiting',
      action: 'Fix',
    })
    expect(statusOf(connection({ status: 'not_connected' }))).toEqual({
      text: 'Not connected',
      tone: 'muted',
      action: 'Connect',
    })
    expect(statusOf(null)).toEqual({ text: 'Not connected', tone: 'muted', action: 'Connect' })
  })
})

describe('connectionMeta', () => {
  it('reads the connector by name or id and the project count', () => {
    const people = [{ id: 'usr_tess', display_name: 'Tess' }]
    expect(connectionMeta(connection({ connected_by: 'usr_tess' }), people)).toBe(
      'by Tess · 1 project',
    )
    expect(
      connectionMeta(
        connection({ connected_by: 'usr_ghost', projects: [{ id: 'a' }, { id: 'b' }] }),
        people,
      ),
    ).toBe('by usr_ghost · 2 projects')
  })
})

describe('money', () => {
  it('USD reads en-US, two decimals unless whole; others read amount then code', () => {
    expect(money({ amount: 1873.4, currency: 'USD' })).toBe('$1,873.40')
    expect(money({ amount: 800, currency: 'USD' })).toBe('$800')
    expect(money({ amount: 12.5, currency: 'EUR' })).toBe('12.5 EUR')
  })
})

describe('sourceKind', () => {
  it('names the four source kinds', () => {
    expect(sourceKind('api_key')).toBe('API key')
    expect(sourceKind('coding_plan')).toBe('Coding plan')
    expect(sourceKind('cloud_iam_role')).toBe('Cloud IAM role · no stored secret')
    expect(sourceKind('company_gateway')).toBe('Company gateway')
  })
})

describe('providerNote', () => {
  it('the iam and gateway notes differ from the key note', () => {
    expect(providerNote('cloud_iam_role')).toBe(
      'Best option: nothing secret is stored. Kroker assumes the role per run and your cloud keeps the data and the bill.',
    )
    expect(providerNote('company_gateway')).toBe(
      'Your gateway keeps the provider keys; Kroker only gets a token for the gateway.',
    )
    expect(providerNote('api_key')).toBe(
      'Use a project key with a spend limit on the provider side. It is stored in the data plane only and shown masked.',
    )
    expect(providerNote('coding_plan')).toBe(
      'Use a project key with a spend limit on the provider side. It is stored in the data plane only and shown masked.',
    )
  })
})

describe('budgetPct', () => {
  it('rounds into 0..100 with the zero rules', () => {
    expect(budgetPct(50, 200)).toBe(25)
    expect(budgetPct(200, 200)).toBe(100)
    expect(budgetPct(30, 90)).toBe(33)
    expect(budgetPct(0, 0)).toBe(0)
    expect(budgetPct(10, 0)).toBe(100)
  })
})

describe('DATA_ROWS', () => {
  it('the eleven rows of the prototype’s PLANES, [data, plane, store, class]', () => {
    expect(DATA_ROWS).toEqual([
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
    ])
    expect(DATA_ROWS).toHaveLength(11)
  })
})
