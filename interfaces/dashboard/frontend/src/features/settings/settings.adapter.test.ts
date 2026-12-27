import { describe, expect, it } from 'vitest'
import {
  RESOURCE_GROUPS,
  canManageProject,
  decidesFor,
  groupOf,
  holders,
  kindName,
  roleLabel,
} from './settings.adapter'

// T1906 RED: the settings reads (v14 §§13, 13.1; FR-ID-012..015,
// FR-ID-020..024, FR-X-018). Pure: roles and kinds read into words, the
// open sets read themselves, and the groups sort the integrations.

describe('roleLabel', () => {
  it('names the seven roles; the open set reads itself', () => {
    expect(roleLabel('owner')).toBe('Owner')
    expect(roleLabel('tech_lead')).toBe('Tech lead')
    expect(roleLabel('product_owner')).toBe('Product owner')
    expect(roleLabel('developer')).toBe('Developer')
    expect(roleLabel('designer')).toBe('Designer')
    expect(roleLabel('qa')).toBe('QA')
    expect(roleLabel('viewer')).toBe('Viewer')
    expect(roleLabel('security_officer')).toBe('security_officer')
  })
})

describe('decidesFor', () => {
  const mappings = [
    { decision_kind: 'gate.plan', role: 'tech_lead' },
    { decision_kind: 'gate.merge', role: 'owner' },
    { decision_kind: 'gate.task', role: 'tech_lead' },
  ]

  it('joins the kinds mapped to the role, em dash when none', () => {
    expect(decidesFor('tech_lead', mappings)).toBe('gate.plan, gate.task')
    expect(decidesFor('owner', mappings)).toBe('gate.merge')
    expect(decidesFor('developer', mappings)).toBe('—')
  })
})

describe('holders', () => {
  const members = [
    { id: 'mem_1', person: { id: 'usr_dana', display_name: 'Dana' }, role: 'owner' },
    { id: 'mem_2', person: { id: 'usr_tess', display_name: 'Tess' }, role: 'tech_lead' },
    { id: 'mem_3', person: { id: 'usr_finn', display_name: 'Finn' }, role: 'tech_lead' },
  ] as never[]

  it('lists the members holding the role, in order', () => {
    expect(holders('tech_lead', members)).toEqual(['Tess', 'Finn'])
    expect(holders('qa', members)).toEqual([])
  })
})

describe('groupOf', () => {
  it('sorts the known kinds into their groups', () => {
    for (const kind of ['github', 'gitlab', 'vercel', 'aws']) expect(groupOf(kind)).toBe('code')
    for (const kind of ['linear', 'jira']) expect(groupOf(kind)).toBe('work')
    for (const kind of ['slack', 'teams', 'email']) expect(groupOf(kind)).toBe('comms')
    for (const kind of ['sentry', 'posthog', 'datadog']) expect(groupOf(kind)).toBe('observe')
    for (const kind of ['stripe', 'sendgrid', 'clerk']) expect(groupOf(kind)).toBe('product')
    for (const kind of ['intercom', 'zendesk']) expect(groupOf(kind)).toBe('support')
    for (const kind of ['figma', 'notion', 'confluence']) expect(groupOf(kind)).toBe('knowledge')
    for (const kind of ['models', 'exa', 'hindsight']) expect(groupOf(kind)).toBe('engine')
    expect(groupOf('mystery')).toBe('other')
  })
})

describe('kindName', () => {
  it('names the known kinds', () => {
    expect(kindName('github')).toBe('GitHub')
    expect(kindName('teams')).toBe('Microsoft Teams')
    expect(kindName('models')).toBe('Model providers')
    expect(kindName('hindsight')).toBe('Hindsight memory')
  })

  it('an unknown kind reads itself', () => {
    expect(kindName('buildkite')).toBe('buildkite')
  })
})

describe('RESOURCE_GROUPS', () => {
  it('the eight groups in order, other drawn only when bound', () => {
    expect(RESOURCE_GROUPS).toEqual([
      { id: 'code', label: 'Code and delivery' },
      { id: 'work', label: 'Work and tickets' },
      { id: 'comms', label: 'People and notifications' },
      { id: 'observe', label: 'Observe and learn' },
      { id: 'product', label: 'Services your product uses' },
      { id: 'support', label: 'Customer support' },
      { id: 'knowledge', label: 'Knowledge and design' },
      { id: 'engine', label: 'Factory engine' },
    ])
    expect(RESOURCE_GROUPS.some((g) => g.id === 'other')).toBe(false)
  })
})

describe('canManageProject', () => {
  it('owner and tech lead manage; nobody else does', () => {
    expect(canManageProject('owner')).toBe(true)
    expect(canManageProject('tech_lead')).toBe(true)
    expect(canManageProject('developer')).toBe(false)
    expect(canManageProject('viewer')).toBe(false)
  })
})

// --- T1907: the access matrices and the quotas ----------------------------

import {
  ACCESS_TOOLS,
  accessRoles,
  accessTools,
  nextLevel,
  nextQuota,
  nextSpaceAccess,
  quotaLabel,
  quotaUsage,
  quotaValue,
  spaceAccess,
} from './settings.adapter'

describe('ACCESS_TOOLS / accessTools / accessRoles', () => {
  it('the six tools lead, then any other in first-seen order', () => {
    expect(ACCESS_TOOLS).toEqual(['github', 'linear', 'sentry', 'stripe', 'figma', 'slack'])
    const grants = [
      { agent_role: 'builder', tool: 'github', level: 'write' },
      { agent_role: 'builder', tool: 'exa', level: 'read' },
      { agent_role: 'reviewer', tool: 'linear', level: 'comment' },
      { agent_role: 'auditor', tool: 'github', level: 'read' },
    ] as never[]
    expect(accessTools(grants)).toEqual([
      'github',
      'linear',
      'sentry',
      'stripe',
      'figma',
      'slack',
      'exa',
    ])
    expect(accessRoles(grants)).toEqual(['builder', 'reviewer', 'auditor'])
    expect(accessTools([])).toEqual(ACCESS_TOOLS)
  })
})

describe('nextLevel', () => {
  it('stripe cycles test mode only; the others run the full ladder', () => {
    expect(nextLevel('stripe', 'none')).toBe('test')
    expect(nextLevel('stripe', 'test')).toBe('none')
    expect(nextLevel('stripe', 'write')).toBe('none') // outside the cycle
    expect(nextLevel('github', 'none')).toBe('read')
    expect(nextLevel('github', 'read')).toBe('comment')
    expect(nextLevel('github', 'comment')).toBe('write')
    expect(nextLevel('github', 'write')).toBe('none')
    expect(nextLevel('github', 'test')).toBe('none') // outside the ladder
  })
})

describe('spaceAccess / nextSpaceAccess', () => {
  it('the flags read write, read or a dash', () => {
    expect(spaceAccess({ read: true, write: true })).toBe('write')
    expect(spaceAccess({ read: true, write: false })).toBe('read')
    expect(spaceAccess({ read: false, write: false })).toBe('—')
  })

  it('the click cycles read, write, dash, back to read', () => {
    expect(nextSpaceAccess({ read: true, write: false })).toEqual({ read: true, write: true })
    expect(nextSpaceAccess({ read: true, write: true })).toEqual({ read: false, write: false })
    expect(nextSpaceAccess({ read: false, write: false })).toEqual({ read: true, write: false })
  })
})

describe('quotaLabel', () => {
  it('names the nine known scopes', () => {
    expect(quotaLabel('agent_session.claims_open')).toEqual({
      scope: 'Per agent session',
      name: 'Claims open at once',
    })
    expect(quotaLabel('agent_session.brain_writes_per_day')).toEqual({
      scope: 'Per agent session',
      name: 'Brain writes per day',
    })
    expect(quotaLabel('agent_session.tokens_per_day')).toEqual({
      scope: 'Per agent session',
      name: 'Tokens per day',
    })
    expect(quotaLabel('experiment.validation_runs_per_day')).toEqual({
      scope: 'Per experiment',
      name: 'Validation runs per day',
    })
    expect(quotaLabel('experiment.sandbox_minutes')).toEqual({
      scope: 'Per experiment',
      name: 'Sandbox minutes',
    })
    expect(quotaLabel('swarm.claims')).toEqual({ scope: 'Per swarm', name: 'Claims' })
    expect(quotaLabel('swarm.budget_usd')).toEqual({ scope: 'Per swarm', name: 'Budget' })
    expect(quotaLabel('project_day.hidden_set_runs')).toEqual({
      scope: 'Per day · project',
      name: 'Hidden-set runs',
    })
    expect(quotaLabel('project_day.brain_storage_mb')).toEqual({
      scope: 'Per day · project',
      name: 'Brain storage growth',
    })
  })

  it('an unknown scope splits raw at the first dot; no dot reads an empty scope', () => {
    expect(quotaLabel('tenant.seats')).toEqual({ scope: 'tenant', name: 'seats' })
    expect(quotaLabel('seats')).toEqual({ scope: '', name: 'seats' })
  })
})

describe('quotaValue', () => {
  it('tokens in millions, budget in dollars, storage in MB and GB', () => {
    expect(quotaValue('agent_session.tokens_per_day', 5000000)).toBe('5M')
    expect(quotaValue('agent_session.tokens_per_day', 2500000)).toBe('2.5M')
    expect(quotaValue('swarm.budget_usd', 40)).toBe('$40')
    expect(quotaValue('project_day.brain_storage_mb', 500)).toBe('500 MB')
    expect(quotaValue('project_day.brain_storage_mb', 1000)).toBe('1 GB')
    expect(quotaValue('agent_session.claims_open', 3)).toBe('3')
    expect(quotaValue('experiment.sandbox_minutes', 60)).toBe('60')
  })
})

describe('nextQuota', () => {
  it('the first option greater than the value, else the first option', () => {
    expect(nextQuota('agent_session.claims_open', 3)).toBe(5)
    expect(nextQuota('agent_session.claims_open', 5)).toBe(2)
    expect(nextQuota('agent_session.tokens_per_day', 5000000)).toBe(10000000)
    expect(nextQuota('swarm.budget_usd', 80)).toBe(20)
    expect(nextQuota('project_day.brain_storage_mb', 500)).toBe(1000)
    expect(nextQuota('tenant.seats', 5)).toBeNull()
  })
})

describe('quotaUsage', () => {
  const usage = [
    { scope: 'session', scope_id: 'ses_1', counter: 'claims_open', used: 2 },
    { scope: 'session', scope_id: 'ses_2', counter: 'claims_open', used: 3 },
    { scope: 'session', scope_id: 'ses_1', counter: 'brain_writes', used: 9 },
    { scope: 'project', scope_id: 'prj_1', counter: 'brain_storage', used: 120 },
  ] as never[]

  it('the quota suffix matches the counter, or its prefix', () => {
    expect(quotaUsage('agent_session.claims_open', usage)).toEqual({
      scope: 'session',
      scope_id: 'ses_2',
      counter: 'claims_open',
      used: 3,
    })
    // brain_storage_mb matches brain_storage by prefix
    expect(quotaUsage('project_day.brain_storage_mb', usage)).toEqual({
      scope: 'project',
      scope_id: 'prj_1',
      counter: 'brain_storage',
      used: 120,
    })
    expect(quotaUsage('swarm.claims', usage)).toBeNull()
  })
})
