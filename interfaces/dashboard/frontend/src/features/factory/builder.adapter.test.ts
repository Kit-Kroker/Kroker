import { describe, expect, it } from 'vitest'
import {
  KIND_IO,
  KIND_LABEL,
  TRIGGERS,
  allowedKinds,
  draftChanges,
  family,
  inferKind,
  instructionsFor,
  slugName,
  stepWho,
  templateFor,
  templates,
  triggerBody,
} from './builder.adapter'

// T2105 RED: the builder reads (v14 §10; FR-BLD-001..005, FR-FAC-033).
// Kinds and their io, the per-phase allowances, the template chips, the
// inference and slug rules, the drafted instructions, triggers, the draft's
// patch changes and the wire mappings.

describe('kinds', () => {
  it('the five kinds read their labels and their io', () => {
    expect(KIND_LABEL).toEqual({
      ask: 'Ask',
      research: 'Research',
      write: 'Write',
      check: 'Check',
      do: 'Do',
    })
    expect(KIND_IO).toEqual({
      ask: 'request and code map → answered questions',
      research: 'question → brief with checked quotes',
      write: 'requirements → document',
      check: 'work → pass or fail with findings',
      do: 'plan → code change and test run',
    })
  })

  it('the step phases allow their kinds; agent and automation allow all five', () => {
    expect(allowedKinds('step', 'understand')).toEqual(['ask', 'research'])
    expect(allowedKinds('step', 'design')).toEqual(['write', 'check'])
    expect(allowedKinds('step', 'build')).toEqual(['do', 'check'])
    expect(allowedKinds('step', 'ship')).toEqual(['check', 'do'])
    expect(allowedKinds('agent')).toEqual(['check', 'write', 'do', 'ask', 'research'])
    expect(allowedKinds('automation')).toEqual(['check', 'write', 'do', 'ask', 'research'])
  })
})

describe('templates', () => {
  it('understand offers the designer ask and the competitor scan', () => {
    expect(templates('step', 'understand')).toEqual([
      {
        label: 'Ask the designer about UI states',
        kind: 'ask',
        description:
          'Ask the designer about empty, loading and error states before the spec is written.',
      },
      {
        label: 'Competitor scan',
        kind: 'research',
        description: 'Look up how two competitors solve this and summarise it with quotes.',
      },
    ])
  })

  it('design offers the migration review and the ADR', () => {
    const rows = templates('step', 'design')
    expect(rows[0]).toEqual({
      label: 'Migration safety review',
      kind: 'check',
      description: 'Check the plan for data migrations that lock tables or cannot be rolled back.',
    })
    expect(rows[1].label).toBe('Write an ADR')
    expect(rows[1].kind).toBe('write')
  })

  it('build offers three and shares them with agent mode; ship restricts Release notes', () => {
    const build = templates('step', 'build')
    expect(build.map((t) => [t.label, t.kind])).toEqual([
      ['Security review', 'check'],
      ['Test gap finder', 'check'],
      ['Docs updater', 'do'],
    ])
    expect(templates('agent').map((t) => t.label)).toEqual(build.map((t) => t.label))
    const ship = templates('step', 'ship')
    expect(ship[0]).toMatchObject({ label: 'Pre-deploy smoke check', kind: 'check' })
    expect(ship[1]).toMatchObject({ label: 'Release notes', kind: 'check' })
  })

  it('automation offers its four with triggers; triage infers research', () => {
    const rows = templates('automation')
    expect(rows.map((t) => [t.label, t.kind, t.trigger])).toEqual([
      ['Review new PRs for security', 'check', 'PR opened'],
      ['Triage new Sentry issues', 'research', 'Sentry issue'],
      ['Weekly dependency bumps', 'do', 'Every Monday'],
      ['Answer @kroker in Slack', 'ask', 'Slack mention'],
    ])
    for (const row of rows) expect(row.description?.length ?? 0).toBeGreaterThan(0)
  })
})

describe('inferKind', () => {
  const all = ['check', 'write', 'do', 'ask', 'research']

  it('the keyword families map in order', () => {
    expect(inferKind('Check every change for security problems', all)).toBe('check')
    expect(inferKind('Review the plan and audit the risks', all)).toBe('check')
    expect(inferKind('Smoke test the stack and lint the code', all)).toBe('check')
    expect(inferKind('Ask the designer about empty states', all)).toBe('ask')
    expect(inferKind('Answer questions and clarify the request', all)).toBe('ask')
    expect(inferKind('Look up how competitors solve this', all)).toBe('research')
    expect(inferKind('Research the options and find out what holds', all)).toBe('research')
    expect(inferKind('Update the README and bump the dependency', all)).toBe('do')
    expect(inferKind('Fix the failing migration', all)).toBe('do')
    expect(inferKind('Write the release notes as an ADR', all)).toBe('write')
    expect(inferKind('Summarise the change as a document', all)).toBe('write')
  })

  it('the result is restricted to the allowed kinds; no match takes the first', () => {
    expect(inferKind('Write release notes for the merge', ['check', 'do'])).toBe('check')
    expect(inferKind('Ask about the migration plan', ['ask', 'research'])).toBe('ask')
    expect(inferKind('Something entirely different', ['do', 'check'])).toBe('do')
  })
})

describe('slugName', () => {
  it('the known subjects take their slugs', () => {
    expect(slugName('Check every change for security problems')).toBe('security-check')
    expect(slugName('Triage new Sentry issues')).toBe('sentry-triage')
    expect(slugName('Bump the weekly dependency updates')).toBe('dependency-bumps')
    expect(slugName('Write the release notes for the merge')).toBe('release-notes')
  })

  it('otherwise the first two long words join; with none it is new-agent', () => {
    expect(slugName('Watch the pull requests')).toBe('watch-pull')
    expect(slugName('Check UI states, always!')).toBe('check-states')
    expect(slugName('Add it now')).toBe('new-agent')
  })
})

describe('instructionsFor', () => {
  it('starts with the name and description and runs a numbered process', () => {
    const text = instructionsFor(
      'check',
      'Check every change for security problems.',
      'security-check',
    )
    expect(
      text.startsWith('You are security-check. Check every change for security problems.'),
    ).toBe(true)
    expect(text).toContain('How to work:')
    expect(text).toMatch(/\n\d\./)
    expect(text.toLowerCase()).toContain('return')
    expect(text).toContain('finding')
    expect(text.trim().split(/\s+/).length).toBeGreaterThanOrEqual(60)
    const research = instructionsFor('research', 'Look things up with quotes.', 'looker')
    expect(research.startsWith('You are looker. Look things up with quotes.')).toBe(true)
    expect(research.trim().split(/\s+/).length).toBeGreaterThanOrEqual(60)
  })
})

describe('family', () => {
  it('names the three families; anything else is empty', () => {
    expect(family('claude-sonnet-4-6')).toBe('claude')
    expect(family('claude-opus-5')).toBe('claude')
    expect(family('glm-5.3')).toBe('glm')
    expect(family('gpt-5-mini')).toBe('gpt')
    expect(family('llama-4')).toBe('')
  })
})

describe('triggers', () => {
  it('the seven triggers sit in order and map to their bodies', () => {
    expect(TRIGGERS).toEqual([
      'PR opened',
      'Linear label',
      'Slack mention',
      'Sentry issue',
      'Every Monday',
      'Every night',
      'Webhook',
    ])
    expect(triggerBody('PR opened')).toEqual({ kind: 'tracker', tracker: 'github' })
    expect(triggerBody('Linear label')).toEqual({ kind: 'tracker', tracker: 'linear' })
    expect(triggerBody('Slack mention')).toEqual({ kind: 'tracker', tracker: 'slack' })
    expect(triggerBody('Sentry issue')).toEqual({ kind: 'tracker', tracker: 'sentry' })
    expect(triggerBody('Every Monday')).toEqual({ kind: 'schedule', schedule: '0 9 * * 1' })
    expect(triggerBody('Every night')).toEqual({ kind: 'schedule', schedule: '0 2 * * *' })
    expect(triggerBody('Webhook')).toBeNull()
  })
})

describe('draftChanges', () => {
  it('a check draft reads its thirteen changes in order', () => {
    const changes = draftChanges({
      name: 'security-check',
      description: 'Check every change for security problems.',
      kind: 'check',
      instructions: 'You are security-check. Look carefully.',
      source: 'src_openai',
      model: 'gpt-5',
      harness: '',
      access: 'read',
      integrations: ['GitHub', 'Web'],
      skills: ['security-basics'],
      readsMemory: true,
      onProblem: 'block',
      asks: '',
    })
    expect(changes).toEqual([
      { field: 'job', value: 'Check every change for security problems.' },
      { field: 'type', value: 'check' },
      { field: 'prompt', value: 'You are security-check. Look carefully.' },
      { field: 'access', value: 'read-only' },
      { field: 'files', value: 'read' },
      { field: 'integrations', value: ['GitHub'] },
      { field: 'web', value: 'search + fetch' },
      { field: 'skills', value: ['security-basics'] },
      { field: 'recall', value: ['gotcha', 'gate_feedback'] },
      { field: 'harness', value: 'kroker' },
      { field: 'source', value: 'src_openai' },
      { field: 'model', value: 'gpt-5' },
      { field: 'on_problem', value: 'block' },
    ])
  })

  it('a do draft carries its harness and write access; a null model drops source and model', () => {
    const doDraft = draftChanges({
      name: 'docs-updater',
      description: 'Update the docs.',
      kind: 'do',
      instructions: 'You are docs-updater.',
      source: 'src_anthropic',
      model: 'claude-sonnet-4',
      harness: 'claude_code',
      access: 'write',
      integrations: [],
      skills: [],
      readsMemory: false,
      onProblem: 'block',
      asks: '',
    })
    expect(doDraft).toEqual([
      { field: 'job', value: 'Update the docs.' },
      { field: 'type', value: 'do' },
      { field: 'prompt', value: 'You are docs-updater.' },
      { field: 'access', value: 'write in its own branch' },
      { field: 'files', value: 'write (own branch)' },
      { field: 'integrations', value: [] },
      { field: 'web', value: 'off' },
      { field: 'skills', value: [] },
      { field: 'recall', value: [] },
      { field: 'harness', value: 'claude_code' },
    ])

    const defaultModel = draftChanges({
      name: 'looker',
      description: 'Look things up.',
      kind: 'research',
      instructions: 'You are looker.',
      source: 'src_zai',
      model: null,
      harness: '',
      access: 'comment',
      integrations: ['Web'],
      skills: [],
      readsMemory: false,
      onProblem: 'block',
      asks: 'tech-lead',
    })
    expect(defaultModel).toEqual([
      { field: 'job', value: 'Look things up.' },
      { field: 'type', value: 'research' },
      { field: 'prompt', value: 'You are looker.' },
      { field: 'access', value: 'read + comment on PR' },
      { field: 'files', value: 'read' },
      { field: 'integrations', value: [] },
      { field: 'web', value: 'search + fetch' },
      { field: 'skills', value: [] },
      { field: 'recall', value: [] },
      { field: 'harness', value: 'kroker' },
    ])
  })

  it('an ask draft carries who answers', () => {
    const changes = draftChanges({
      name: 'asker',
      description: 'Ask the designer.',
      kind: 'ask',
      instructions: 'You are asker.',
      source: 'src_zai',
      model: 'glm-5.3',
      harness: '',
      access: 'read',
      integrations: [],
      skills: [],
      readsMemory: false,
      onProblem: 'block',
      asks: 'product-owner',
    })
    expect(changes.at(-1)).toEqual({ field: 'asks', value: 'product-owner' })
    expect(changes).not.toContainEqual({ field: 'on_problem', value: 'block' })
  })
})

describe('wire mappings', () => {
  it('stepWho maps the kinds to the wire who', () => {
    expect(stepWho('check')).toBe('reviewer')
    expect(stepWho('do')).toBe('builder')
    expect(stepWho('research')).toBe('researcher')
    expect(stepWho('ask')).toBe('coordinator')
    expect(stepWho('write')).toBe('builder')
  })

  it('templateFor maps the kinds to the built-ins', () => {
    expect(templateFor('check')).toBe('reviewer')
    expect(templateFor('write')).toBe('architect')
    expect(templateFor('do')).toBe('dev')
    expect(templateFor('ask')).toBe('clarify')
    expect(templateFor('research')).toBe('research')
  })
})
