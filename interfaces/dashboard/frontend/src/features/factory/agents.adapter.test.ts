import { describe, expect, it } from 'vitest'
import {
  EXEC_NAMES,
  PACKS,
  ROWS,
  SECTIONS,
  checks,
  disabledReason,
  effectiveYaml,
  execOf,
  groupOf,
  isCustom,
  offReason,
  packMatches,
  sourceWord,
  whereOptions,
} from './agents.adapter'

// T2103 RED: the agents reads (v14 §8.1-8.4; FR-X-018; AS-FAC-09/10/12).
// The row model per section, the off and disabled rules, the packs, the
// publishing checks and the effective yaml.

describe('groupOf', () => {
  it('sorts the templates into Check, Change code and Write', () => {
    expect(groupOf('reviewer')).toBe('Check')
    expect(groupOf('qa')).toBe('Check')
    expect(groupOf('merge_verdict')).toBe('Check')
    expect(groupOf('merge-verdict')).toBe('Check')
    expect(groupOf('risk')).toBe('Check')
    expect(groupOf('dev')).toBe('Change code')
    expect(groupOf('test')).toBe('Change code')
    expect(groupOf('devops')).toBe('Change code')
    expect(groupOf('clarify')).toBe('Write')
    expect(groupOf('planner')).toBe('Write')
  })
})

describe('isCustom', () => {
  it('a name that is not the normalised template is custom', () => {
    expect(isCustom({ name: 'security-scan', template: 'reviewer' })).toBe(true)
    expect(isCustom({ name: 'merge-verdict', template: 'merge_verdict' })).toBe(false)
    expect(isCustom({ name: 'risk', template: 'risk' })).toBe(false)
  })
})

describe('execOf', () => {
  it('a builtin runtime is Kroker; a harness names its harness', () => {
    expect(execOf({ runtime: 'builtin' }, undefined)).toBe('kroker')
    expect(execOf({ runtime: 'builtin' }, 'opencode')).toBe('kroker')
    expect(execOf({ runtime: 'harness' }, 'opencode')).toBe('opencode')
    expect(execOf({ runtime: 'harness' }, undefined)).toBe('')
    expect(execOf({ runtime: 'harness' }, 'cursor')).toBe('cursor')
  })

  it('the five exec names read their words', () => {
    expect(EXEC_NAMES.kroker).toBe('Kroker runs it')
    expect(EXEC_NAMES.claude_code).toBe('Claude Code')
    expect(EXEC_NAMES.opencode).toBe('OpenCode')
    expect(EXEC_NAMES.cursor).toBe('Cursor')
    expect(EXEC_NAMES.sdk).toBe('Your agent · SDK')
  })
})

describe('SECTIONS and ROWS', () => {
  it('the nine sections sit in order', () => {
    expect(SECTIONS.map((s) => s.id)).toEqual([
      'essentials',
      'model',
      'instructions',
      'memory',
      'tools',
      'safety',
      'output',
      'execution',
      'evaluation',
    ])
    expect(SECTIONS.map((s) => s.label)).toEqual([
      'Essentials',
      'Model',
      'Instructions',
      'Memory & context',
      'Tools & access',
      'Safety',
      'Output & checks',
      'Execution',
      'Evaluation',
    ])
  })

  it('essentials holds its rows with their controls and options', () => {
    const fields = ROWS.essentials.map((r) => r.field)
    expect(fields).toEqual([
      'job',
      'harness',
      'pack',
      'source',
      'model',
      'budget',
      'files',
      'integrations',
      'recall',
      'notebook',
    ])
    const byField = Object.fromEntries(ROWS.essentials.map((r) => [r.field, r]))
    expect(byField.job.label).toBe('Job')
    expect(byField.job.control).toBe('text')
    expect(byField.harness.options?.map((o) => o.value)).toEqual([
      'kroker',
      'claude_code',
      'opencode',
      'cursor',
      'sdk',
    ])
    expect(byField.pack.options?.map((o) => o.label)).toEqual([
      'Careful judge',
      'Coder',
      'Researcher',
      'Writer',
    ])
    expect(byField.budget.options?.map((o) => o.label)).toEqual([
      '$0.50',
      '$2',
      '$5',
      '$10',
      'none',
    ])
    expect(byField.budget.options?.map((o) => String(o.value))).toEqual([
      '0.5',
      '2',
      '5',
      '10',
      'null',
    ])
    expect(byField.files.options?.map((o) => o.label)).toEqual([
      'none',
      'read',
      'write (own branch)',
    ])
    expect(byField.integrations.options?.map((o) => o.label)).toEqual([
      'GitHub',
      'Linear',
      'Sentry',
      'Slack',
      'Figma',
    ])
    expect(byField.recall.options).toEqual([
      { value: 'gotcha', label: 'Gotchas' },
      { value: 'gate_feedback', label: 'Gate decisions' },
      { value: 'stage_summary', label: 'Stage summaries' },
      { value: 'research_leads', label: 'Research leads' },
      { value: 'run_summary', label: 'Run summaries' },
    ])
    expect(byField.notebook.options?.map((o) => o.label)).toEqual([
      'off',
      'this run',
      'this agent · project',
      'shared · project',
    ])
    expect(byField.notebook.planned).toBe(true)
  })

  it('model, instructions, memory, tools, safety and output hold their rows', () => {
    expect(ROWS.model.map((r) => [r.field, r.control, r.planned ?? false])).toEqual([
      ['fallback', 'seg', false],
      ['thinking', 'seg', false],
      ['at_budget', 'seg', false],
      ['advisor', 'seg', true],
    ])
    expect(ROWS.model.find((r) => r.field === 'fallback')?.options?.map((o) => o.label)).toEqual([
      'none',
      'glm-5.2 · z.ai',
      'claude-sonnet-4-6 · Anthropic',
    ])
    expect(ROWS.model.find((r) => r.field === 'at_budget')?.options?.map((o) => o.label)).toEqual([
      'wrap up',
      'stop',
    ])
    expect(ROWS.instructions.map((r) => [r.field, r.control])).toEqual([
      ['prompt', 'textarea'],
      ['skills', 'chips'],
      ['repo_context', 'seg'],
      ['reminders', 'toggle'],
    ])
    expect(ROWS.memory.map((r) => [r.field, r.control])).toEqual([
      ['banks', 'seg'],
      ['retain', 'seg'],
      ['context_budget_tokens', 'seg'],
      ['compaction', 'seg'],
      ['conversation_search', 'toggle'],
    ])
    expect(ROWS.memory.find((r) => r.field === 'context_budget_tokens')?.options).toEqual([
      { value: 15000, label: '15k' },
      { value: 30000, label: '30k' },
      { value: 60000, label: '60k' },
    ])
    expect(ROWS.tools.map((r) => [r.field, r.control])).toEqual([
      ['shell', 'seg'],
      ['web', 'seg'],
      ['tool_budget', 'seg'],
    ])
    expect(ROWS.safety.map((r) => [r.field, r.control, r.planned ?? false])).toEqual([
      ['permissions', 'seg', false],
      ['access_rules', 'info', false],
      ['tool_call_judge', 'toggle', true],
      ['injection_defence', 'toggle', false],
      ['redact_secrets', 'toggle', false],
      ['loops', 'seg', false],
    ])
    expect(ROWS.output.map((r) => [r.field, r.control])).toEqual([
      ['result', 'info'],
      ['validation_retries', 'seg'],
      ['self_review', 'toggle'],
      ['must_pass_tests', 'toggle'],
    ])
    expect(
      ROWS.output.find((r) => r.field === 'validation_retries')?.options?.map((o) => o.value),
    ).toEqual([1, 2, 3])
  })

  it('execution and evaluation hold their rows; where rides the exec', () => {
    expect(ROWS.execution.map((r) => [r.field, r.control, r.planned ?? false])).toEqual([
      ['where', 'seg', false],
      ['timeout', 'seg', false],
      ['sub_agents', 'seg', true],
    ])
    expect(whereOptions('kroker').map((o) => o.label)).toEqual(['Kroker worker', 'Docker', 'E2B'])
    expect(whereOptions('kroker').map((o) => o.disabled ?? false)).toEqual([false, true, true])
    expect(whereOptions('opencode').map((o) => o.label)).toEqual(['Worktree · harness pool'])
    expect(ROWS.evaluation.map((r) => [r.field, r.control])).toEqual([
      ['eval_cases', 'info'],
      ['mode', 'seg'],
      ['versions', 'info'],
    ])
    expect(ROWS.evaluation.find((r) => r.field === 'mode')?.options?.map((o) => o.label)).toEqual([
      'shadow',
      'live',
    ])
  })
})

describe('sourceWord', () => {
  it('names the six sources; an unserved field is not set', () => {
    expect(sourceWord('company')).toBe('company')
    expect(sourceWord('instance')).toBe('instance')
    expect(sourceWord('project')).toBe('project')
    expect(sourceWord('role_file')).toBe('role file')
    expect(sourceWord('agent')).toBe('agent')
    expect(sourceWord('edited')).toBe('edited')
    expect(sourceWord(undefined)).toBe('not set')
  })
})

describe('offReason', () => {
  const harnessCtx = { custom: false, template: 'reviewer' }

  it('a harness agent runs its own loop: the loop-side rows read off', () => {
    for (const field of [
      'notebook',
      'thinking',
      'at_budget',
      'advisor',
      'reminders',
      'compaction',
      'conversation_search',
      'tool_budget',
      'tool_call_judge',
      'injection_defence',
      'loops',
      'self_review',
      'sub_agents',
    ]) {
      expect(offReason(field, 'opencode', harnessCtx)).toBe('OpenCode runs its own loop')
    }
    expect(offReason('validation_retries', 'opencode', harnessCtx)).toBe(
      'Harness output is not schema-validated',
    )
  })

  it('the prompt reads off only for a non-custom Change code harness agent', () => {
    expect(offReason('prompt', 'opencode', { custom: false, template: 'dev' })).toBe(
      'Harness roles carry no prompt of ours: the code stage builds the task prompt from the contract',
    )
    expect(offReason('prompt', 'opencode', { custom: true, template: 'dev' })).toBeNull()
    expect(offReason('prompt', 'opencode', { custom: false, template: 'reviewer' })).toBeNull()
    expect(offReason('prompt', 'kroker', harnessCtx)).toBeNull()
  })

  it('must_pass_tests reads off unless Change code; Kroker leaves the rest on', () => {
    expect(offReason('must_pass_tests', 'kroker', { custom: false, template: 'reviewer' })).toBe(
      'Only for Change code',
    )
    expect(offReason('must_pass_tests', 'kroker', { custom: false, template: 'dev' })).toBeNull()
    expect(offReason('thinking', 'kroker', harnessCtx)).toBeNull()
    expect(offReason('notebook', 'kroker', harnessCtx)).toBeNull()
  })
})

describe('disabledReason', () => {
  it('the harness options carry their refusals', () => {
    expect(disabledReason('harness', 'kroker', 'dev')).toBe('Kroker-run agents do not edit repos')
    expect(disabledReason('harness', 'kroker', 'reviewer')).toBeNull()
    expect(disabledReason('harness', 'claude_code', 'reviewer')).toBe(
      'Harness agents return a diff, not a typed verdict (deliverable schema planned)',
    )
    expect(disabledReason('harness', 'opencode', 'clarify')).toBe(
      'Harness agents return a diff, not a typed verdict (deliverable schema planned)',
    )
    expect(disabledReason('harness', 'cursor', 'planner')).toBe(
      'Harness agents return a diff, not a typed verdict (deliverable schema planned)',
    )
    expect(disabledReason('harness', 'sdk', 'dev')).toBe('SDK harness is planned')
    expect(disabledReason('harness', 'opencode', 'dev')).toBeNull()
  })

  it('files write only for Change code', () => {
    expect(disabledReason('files', 'write (own branch)', 'reviewer')).toBe(
      'Only Change code agents write',
    )
    expect(disabledReason('files', 'write (own branch)', 'dev')).toBeNull()
    expect(disabledReason('files', 'read', 'reviewer')).toBeNull()
  })
})

describe('packs', () => {
  it('the four packs carry their values; a pack matches when every value equals', () => {
    expect(PACKS['Careful judge']).toEqual({
      thinking: 'high',
      self_review: true,
      permissions: 'read-only',
      files: 'read',
      loops: 'stop',
    })
    expect(PACKS.Coder).toEqual({
      files: 'write (own branch)',
      shell: 'allowlist',
      must_pass_tests: true,
      loops: 'nudge',
      tool_budget: '50 per tool',
    })
    expect(PACKS.Researcher).toEqual({
      web: 'search + fetch',
      compaction: 'summarize',
      conversation_search: true,
    })
    expect(PACKS.Writer).toEqual({ thinking: 'medium', self_review: true, files: 'read' })
    expect(packMatches(PACKS['Careful judge'])).toEqual(['Careful judge'])
    expect(packMatches({ thinking: 'high' })).toEqual([])
    expect(packMatches({})).toEqual([])
  })
})

describe('checks', () => {
  it('the known checks read their titles, details and tones', () => {
    const rows = checks(
      [
        'same_family_as_dev',
        'thin_prompt',
        'no_eval_cases',
        'cursor_enforces_no_access_rules',
        'opencode_cannot_ask_a_person',
        'no_budget',
      ],
      42,
    )
    expect(rows).toEqual([
      {
        id: 'same_family_as_dev',
        title: 'Same model family as dev',
        detail: expect.any(String),
        tone: 'failed',
      },
      {
        id: 'thin_prompt',
        title: 'Thin prompt · 42 words',
        detail: expect.any(String),
        tone: 'waiting',
      },
      { id: 'no_eval_cases', title: 'No eval cases', detail: expect.any(String), tone: 'waiting' },
      {
        id: 'cursor_enforces_no_access_rules',
        title: 'Cursor enforces no access rules',
        detail: expect.any(String),
        tone: 'failed',
      },
      {
        id: 'opencode_cannot_ask_a_person',
        title: 'OpenCode cannot ask a person',
        detail: expect.any(String),
        tone: 'waiting',
      },
      { id: 'no_budget', title: 'No budget', detail: expect.any(String), tone: 'waiting' },
    ])
    expect(rows[0].detail.length).toBeGreaterThan(0)
  })

  it('a thin prompt without a served count drops the number; an unknown id names itself', () => {
    expect(checks(['thin_prompt'], undefined)[0].title).toBe('Thin prompt')
    expect(checks(['zz_custom'] as never)[0].title).toBe('zz_custom')
  })
})

describe('effectiveYaml', () => {
  const values = {
    source: 'src_anthropic',
    model: 'claude-sonnet-4',
    fallback: 'gpt-5',
    thinking: 'high',
    budget: 2,
    validation_retries: 2,
    context_budget_tokens: 30000,
    banks: 'project only',
    recall: ['gotcha', 'gate_feedback'],
    retain: 'gotchas too',
    notebook: 'this agent · project',
    files: 'read',
    shell: 'allowlist',
    web: 'search + fetch',
    integrations: ['GitHub', 'Linear'],
    self_review: true,
    reminders: true,
    injection_defence: true,
    tool_call_judge: true,
    conversation_search: true,
    compaction: 'summarize',
    loops: 'stop',
    repo_context: 'AGENTS.md at root',
    skills: ['review-checklist'],
    tool_budget: '50 per tool',
    prompt: `${'word '.repeat(120).trim()}`,
  }

  it('a Kroker agent in a project reads the full effective yaml', () => {
    expect(effectiveYaml('reviewer', 'Billing', values)).toBe(
      [
        '# agents/reviewer/agent.yaml · effective in Billing',
        'kind: proposer',
        'model: src_anthropic:claude-sonnet-4',
        'fallback: gpt-5',
        'thinking: high',
        'budget_usd: 2',
        'validation_retries: 2',
        'context_budget_tokens: 30000',
        'memory:',
        '  banks: project only',
        '  recall: [gotcha, gate_feedback]',
        '  retain: gotchas too',
        '  notebook: this agent · project',
        'access:',
        '  files: read',
        '  shell: allowlist',
        '  web: search + fetch',
        '  integrations: [GitHub, Linear]',
        'capabilities:',
        '  - RefineOutput',
        '  - SystemReminders',
        '  - PromptInjectionDefender',
        '  - ToolCallJudge',
        '  - DetectLoops(stop)',
        '  - Compaction(summarize)',
        '  - ConversationSearch',
        '  - ToolBudgets',
        '  - RepoContext',
        '  - Skills',
        'instructions: instructions.md  # 120 words',
      ].join('\n'),
    )
  })

  it('a harness Change code agent without a project keeps the short yaml', () => {
    expect(
      effectiveYaml('dev', null, {
        harness: 'opencode',
        source: 'src_openai',
        model: 'gpt-5',
        files: 'write (own branch)',
      }),
    ).toBe(
      [
        '# agents/dev/agent.yaml · effective',
        'kind: harness',
        'harness: opencode',
        'model: src_openai:gpt-5',
        'access:',
        '  files: write (own branch)',
        'instructions: none · built by the code stage',
      ].join('\n'),
    )
  })

  it('only known values get lines: off thinking drops, no budget reads null', () => {
    const yaml = effectiveYaml('reviewer', null, { thinking: 'off', budget: null })
    expect(yaml).toContain('budget_usd: null')
    expect(yaml).not.toContain('thinking:')
    expect(yaml).not.toContain('instructions:')
  })
})
