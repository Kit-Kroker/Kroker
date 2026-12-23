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
