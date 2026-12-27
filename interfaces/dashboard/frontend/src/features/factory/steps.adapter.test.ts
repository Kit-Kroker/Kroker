import { describe, expect, it } from 'vitest'
import { decisionKind, gateBadge, removeRefusal, roleLabel, stepInfo } from './steps.adapter'

// T2102 RED: the step reads (v14 §7.3-7.5; FR-FAC-011..015, FR-CON-012).
// stepInfo turns a step key into its card and panel words; removeRefusal,
// roleLabel, gateBadge and decisionKind serve the cards and the panel.

describe('stepInfo', () => {
  it('the automatic steps read their names, purposes and the Automatic doneBy', () => {
    expect(stepInfo('intake')).toMatchObject({
      name: 'Intake',
      kind: 'auto',
      doneBy: 'Automatic',
      purpose: 'Reads the request and decides whether the code needs mapping first.',
    })
    expect(stepInfo('context')).toMatchObject({
      name: 'Map the code',
      kind: 'auto',
      mark: 'only for existing repos',
      purpose: 'Maps the existing repository so later steps know where things live.',
    })
    expect(stepInfo('plan-check')).toMatchObject({
      name: 'Plan check',
      kind: 'auto',
      purpose: 'Checks the plan is complete before any code is written.',
    })
    expect(stepInfo('analyze')).toMatchObject({
      name: 'Analyze',
      kind: 'auto',
      purpose: 'Lint, security scan, build and coverage on the result.',
    })
    expect(stepInfo('merge')).toMatchObject({
      name: 'Merge',
      kind: 'auto',
      purpose: 'Opens the pull request and waits for approval.',
    })
    expect(stepInfo('deploy')).toMatchObject({
      name: 'Deploy',
      kind: 'auto',
      purpose: 'Deploys the merged change.',
    })
  })

  it('the input steps read their doneBy and purposes', () => {
    expect(stepInfo('seed.spec')).toMatchObject({
      name: 'Fixed spec',
      kind: 'input',
      doneBy: 'Your input',
      purpose: 'Uses a spec written in advance.',
    })
    expect(stepInfo('seed.plan')).toMatchObject({
      name: 'Fixed plan',
      kind: 'input',
      doneBy: 'Your input',
      purpose: 'Uses a plan written in advance.',
    })
  })

  it('the agent steps read their roles, memory and loop flags', () => {
    expect(stepInfo('research')).toMatchObject({
      name: 'Research',
      kind: 'agent',
      roles: ['research'],
      memory: 'Reads leads only',
      purpose: 'Looks things up and writes a brief; every quote is checked against its page.',
    })
    expect(stepInfo('clarify')).toMatchObject({
      name: 'Clarify',
      kind: 'agent',
      roles: ['clarify'],
      memory: 'Reads project memory',
      purpose: 'Turns the request into requirements and asks what it cannot work out.',
    })
    expect(stepInfo('architecture')).toMatchObject({
      name: 'Architecture',
      kind: 'agent',
      roles: ['architect'],
      loop: true,
      memory: 'Reads project memory',
      purpose: 'Writes the architecture spec: what changes, where and why.',
    })
    expect(stepInfo('plan')).toMatchObject({
      name: 'Plan',
      kind: 'agent',
      roles: ['planner'],
      loop: true,
      memory: 'Reads project memory',
      purpose: 'Splits the spec into tasks, each with the tests that prove it.',
    })
    expect(stepInfo('code')).toMatchObject({
      name: 'Code',
      kind: 'agent',
      roles: ['dev', 'reviewer', 'qa'],
      purpose:
        'Writes code task by task; each task is tested and reviewed, with up to 2 fix attempts.',
    })
    expect(stepInfo('research').loop).toBe(false)
    expect(stepInfo('code').loop).toBe(false)
  })

  it('keys normalise: underscores collapse, architect and map alias', () => {
    expect(stepInfo('seed_spec')).toEqual(stepInfo('seed-spec'))
    expect(stepInfo('architect')).toEqual(stepInfo('architecture'))
    expect(stepInfo('map')).toEqual(stepInfo('context'))
  })

  it('an unknown key names itself with no purpose and no roles', () => {
    const info = stepInfo('zz_custom')
    expect(info).toMatchObject({ name: 'zz_custom', purpose: '', kind: 'agent', roles: [] })
    expect(info.loop).toBe(false)
  })
})

describe('removeRefusal', () => {
  it('the seven protected steps read their refusals with the suffix', () => {
    expect(removeRefusal({ key: 'intake' })).toBe(
      'Intake is a fixed entry step. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'clarify' })).toBe(
      'Architecture needs its output. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'architecture' })).toBe(
      'Plan needs its output. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'plan' })).toBe(
      'Code needs its output. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'code' })).toBe(
      'Analyze and Merge need its output. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'merge' })).toBe(
      'Deploy needs its output. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'deploy' })).toBe(
      'Deploy is a fixed terminal step. Use another pipeline instead.',
    )
  })

  it('any other fixed step refuses generically; removable steps read null', () => {
    expect(removeRefusal({ key: 'zz_custom', fixed: true })).toBe(
      'This step is fixed. Use another pipeline instead.',
    )
    expect(removeRefusal({ key: 'research' })).toBeNull()
    expect(removeRefusal({ key: 'plan-check' })).toBeNull()
    expect(removeRefusal({ key: 'context' })).toBeNull()
    expect(removeRefusal({ key: 'zz_custom' })).toBeNull()
  })
})

describe('roleLabel', () => {
  it('underscores become spaces and the first letter caps', () => {
    expect(roleLabel('product_owner')).toBe('Product owner')
    expect(roleLabel('tech_lead')).toBe('Tech lead')
    expect(roleLabel('owner')).toBe('Owner')
    expect(roleLabel('designer')).toBe('Designer')
    expect(roleLabel('qa')).toBe('Qa')
  })
})

describe('gateBadge', () => {
  const gated = (policy: 'always_asks' | 'asks_if_unsure' | 'never_asks') => ({
    key: 'plan',
    gate: { policy, deciding_role: 'person' as const },
  })
  const reviewed = {
    key: 'lint_shim',
    gate: { policy: 'always_asks' as const, deciding_role: 'reviewer' as const },
  }

  it('no gate or never_asks reads the empty badge', () => {
    expect(gateBadge({ key: 'research' }, undefined)).toBe('')
    expect(gateBadge(gated('never_asks'), undefined)).toBe('')
  })

  it('a person gate names a person; a resolved member role names it', () => {
    expect(gateBadge(gated('always_asks'), undefined)).toBe('✋ a person')
    expect(gateBadge(gated('always_asks'), 'tech_lead')).toBe('✋ Tech lead')
    expect(gateBadge(reviewed, undefined)).toBe('✋ Reviewer')
  })

  it('asks_if_unsure appends its tail', () => {
    expect(gateBadge(gated('asks_if_unsure'), undefined)).toBe('✋ a person · if unsure')
    expect(gateBadge(gated('asks_if_unsure'), 'product_owner')).toBe('✋ Product owner · if unsure')
  })
})

describe('decisionKind', () => {
  it('maps the four gates and clarify; other steps read null', () => {
    expect(decisionKind('architecture')).toBe('gate.architecture')
    expect(decisionKind('plan')).toBe('gate.plan')
    expect(decisionKind('merge')).toBe('gate.merge')
    expect(decisionKind('deploy')).toBe('gate.deploy')
    expect(decisionKind('clarify')).toBe('clarify')
    expect(decisionKind('code')).toBeNull()
    expect(decisionKind('zz_custom')).toBeNull()
  })
})
