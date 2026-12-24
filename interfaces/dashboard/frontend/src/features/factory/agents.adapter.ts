// The Agents tab's model (v14 §8.1-8.4). The API serves a flat list of
// {name, value, source} per agent; which rows there are, where they sit and
// what each control offers is v14 §8.3, held here.
import type { components } from '../../api/generated/control-plane/schema'

type Schemas = components['schemas']
export type CheckId = Schemas['AgentConfig']['what_will_run'][number]
export type FieldSource = Schemas['AgentConfig']['fields'][number]['source']
export type FieldValue = string | number | boolean | string[] | null

export type Group = 'Check' | 'Write' | 'Change code'
export type SectionId =
  | 'essentials'
  | 'model'
  | 'instructions'
  | 'memory'
  | 'tools'
  | 'safety'
  | 'output'
  | 'execution'
  | 'evaluation'
export type Control = 'text' | 'textarea' | 'seg' | 'chips' | 'toggle' | 'info'

export interface Option {
  value: string | number | null
  label: string
  disabled?: boolean
}

export interface Row {
  field: string
  label: string
  hint: string
  control: Control
  options?: Option[]
  planned?: boolean
}

export interface AgentKind {
  template: string
  custom: boolean
}

const CHECK = new Set(['reviewer', 'qa', 'merge-verdict', 'risk'])
const CODE = new Set(['dev', 'test', 'devops'])

const slug = (value: string): string => value.toLowerCase().replace(/[_ ]/g, '-')

export function groupOf(template: string): Group {
  if (CHECK.has(slug(template))) return 'Check'
  return CODE.has(slug(template)) ? 'Change code' : 'Write'
}

export function isCustom(agent: { name: string; template: string }): boolean {
  return slug(agent.name) !== slug(agent.template)
}

export const EXEC_NAMES: Record<string, string> = {
  kroker: 'Kroker runs it',
  claude_code: 'Claude Code',
  opencode: 'OpenCode',
  cursor: 'Cursor',
  sdk: 'Your agent · SDK',
}

export const execName = (exec: string): string => EXEC_NAMES[exec] ?? 'Harness'

/** Who runs the loop: '' when a harness agent's harness is not served. */
export function execOf(agent: { runtime: 'builtin' | 'harness' }, served: unknown): string {
  if (agent.runtime === 'builtin') return 'kroker'
  return typeof served === 'string' ? served : ''
}

export const SECTIONS: { id: SectionId; label: string }[] = [
  { id: 'essentials', label: 'Essentials' },
  { id: 'model', label: 'Model' },
  { id: 'instructions', label: 'Instructions' },
  { id: 'memory', label: 'Memory & context' },
  { id: 'tools', label: 'Tools & access' },
  { id: 'safety', label: 'Safety' },
  { id: 'output', label: 'Output & checks' },
  { id: 'execution', label: 'Execution' },
  { id: 'evaluation', label: 'Evaluation' },
]

const named = (...labels: string[]): Option[] => labels.map((label) => ({ value: label, label }))

const row = (
  field: string,
  label: string,
  control: Control,
  hint: string,
  options?: Option[],
  planned?: boolean,
): Row => ({
  field,
  label,
  control,
  hint,
  ...(options ? { options } : {}),
  ...(planned ? { planned } : {}),
})

export const PACKS: Record<string, Record<string, FieldValue>> = {
  'Careful judge': {
    thinking: 'high',
    self_review: true,
    permissions: 'read-only',
    files: 'read',
    loops: 'stop',
  },
  Coder: {
    files: 'write (own branch)',
    shell: 'allowlist',
    must_pass_tests: true,
    loops: 'nudge',
    tool_budget: '50 per tool',
  },
  Researcher: { web: 'search + fetch', compaction: 'summarize', conversation_search: true },
  Writer: { thinking: 'medium', self_review: true, files: 'read' },
}

// `source` and `model` take their options from the connected sources.
export const ROWS: Record<SectionId, Row[]> = {
  essentials: [
    row('job', 'Job', 'text', 'What this agent is for, in plain words'),
    row(
      'harness',
      'How it runs',
      'seg',
      'Who runs the loop',
      Object.entries(EXEC_NAMES).map(([value, label]) => ({ value, label })),
    ),
    row(
      'pack',
      'Starting setup',
      'seg',
      'A pack sets several options at once; you can change each after',
      named(...Object.keys(PACKS)),
    ),
    row('source', 'Model source', 'seg', 'Connections from Settings → Models and keys', []),
    row('model', 'Model', 'seg', 'Only models this source serves', []),
    row('budget', 'Budget per run', 'seg', 'Above it the run asks the Owner', [
      { value: 0.5, label: '$0.50' },
      { value: 2, label: '$2' },
      { value: 5, label: '$5' },
      { value: 10, label: '$10' },
      { value: null, label: 'none' },
    ]),
    row(
      'files',
      'Files',
      'seg',
      'Inside the task worktree only',
      named('none', 'read', 'write (own branch)'),
    ),
    row(
      'integrations',
      'Integrations',
      'chips',
      'Through the project’s connections, never its own keys',
      named('GitHub', 'Linear', 'Sentry', 'Slack', 'Figma'),
    ),
    row('recall', 'Reads from memory', 'chips', 'Factory memory, project and org banks', [
      { value: 'gotcha', label: 'Gotchas' },
      { value: 'gate_feedback', label: 'Gate decisions' },
      { value: 'stage_summary', label: 'Stage summaries' },
      { value: 'research_leads', label: 'Research leads' },
      { value: 'run_summary', label: 'Run summaries' },
    ]),
    row(
      'notebook',
      'Own notebook',
      'seg',
      'Working memory between runs, separate from factory memory',
      named('off', 'this run', 'this agent · project', 'shared · project'),
      true,
    ),
  ],
  model: [
    row(
      'fallback',
      'Fallback',
      'seg',
      'Used when the main model fails or refuses',
      named('none', 'glm-5.2 · z.ai', 'claude-sonnet-4-6 · Anthropic'),
    ),
    row(
      'thinking',
      'Thinking',
      'seg',
      'Extended reasoning effort',
      named('off', 'low', 'medium', 'high'),
    ),
    row(
      'at_budget',
      'At the budget',
      'seg',
      'What happens when the budget runs out',
      named('wrap up', 'stop'),
    ),
    row(
      'advisor',
      'Advisor',
      'seg',
      'Consult a stronger model mid-run on hard steps',
      named('off', 'claude-opus-5'),
      true,
    ),
  ],
  instructions: [
    row('prompt', 'System prompt', 'textarea', 'Versioned; changes go through prompt-gate'),
    row(
      'skills',
      'Skills',
      'chips',
      'SKILL.md files loaded on demand',
      named('review-checklist', 'security-basics', 'sql-safety', 'repo-conventions'),
    ),
    row(
      'repo_context',
      'Repo context',
      'seg',
      'Which AGENTS.md files it reads',
      named('off', 'AGENTS.md at root', 'nested AGENTS.md'),
    ),
    row('reminders', 'Reminders', 'toggle', 'Re-inject key rules in long runs'),
  ],
  memory: [
    row('banks', 'Banks', 'seg', 'Which memory banks it reads', [
      ...named('project only', 'project + org'),
    ]),
    row(
      'retain',
      'Writes to memory',
      'seg',
      'Retained after the stage succeeds; secrets are scrubbed',
      named('nothing', 'stage summary', 'gotchas too'),
    ),
    row('context_budget_tokens', 'Context budget', 'seg', 'Enforced when the prompt is assembled', [
      { value: 15000, label: '15k' },
      { value: 30000, label: '30k' },
      { value: 60000, label: '60k' },
    ]),
    row(
      'compaction',
      'Long runs',
      'seg',
      'How old turns are kept short',
      named('none', 'clear tool results', 'summarize'),
    ),
    row('conversation_search', 'Search past turns', 'toggle', 'Find what compaction dropped'),
  ],
  tools: [
    row('shell', 'Shell', 'seg', 'Commands in the worktree', named('off', 'allowlist', 'full')),
    row('web', 'Web', 'seg', 'Search and read pages', named('off', 'search + fetch')),
    row(
      'tool_budget',
      'Tool budget',
      'seg',
      'Caps calls per tool and refuses exact repeats',
      named('none', '20 per tool', '50 per tool'),
    ),
  ],
  safety: [
    row(
      'permissions',
      'Permissions',
      'seg',
      'What it may do without asking',
      named('read-only', 'auto', 'full'),
    ),
    row('access_rules', 'Access rules', 'info', 'From the company containment policy'),
    row(
      'tool_call_judge',
      'Tool call judge',
      'toggle',
      'A second model blocks risky calls before they run',
      undefined,
      true,
    ),
    row(
      'injection_defence',
      'Injection defence',
      'toggle',
      'Withholds tool results that try to steer the agent',
    ),
    row('redact_secrets', 'Redact secrets', 'toggle', 'In inputs, tool results and output'),
    row('loops', 'Loops', 'seg', 'When it repeats itself', named('off', 'nudge', 'stop')),
  ],
  output: [
    row('result', 'Result', 'info', 'What it returns'),
    row(
      'validation_retries',
      'Retries on bad output',
      'seg',
      'validation_retries · 1 to 5',
      [1, 2, 3].map((n) => ({ value: n, label: String(n) })),
    ),
    row(
      'self_review',
      'Self-review before finishing',
      'toggle',
      'Sends it back once to improve its answer',
    ),
    row(
      'must_pass_tests',
      'Must pass tests',
      'toggle',
      'Cannot finish after edits until tests pass',
    ),
  ],
  execution: [
    row('where', 'Where it runs', 'seg', 'The worker or pool that runs it', []),
    row('timeout', 'Time limit', 'seg', 'Per run', named('10m', '30m', '2h')),
    row(
      'sub_agents',
      'Sub-agents',
      'seg',
      'Delegate parts of the job, with a hard call cap',
      named('off', 'up to 3', 'up to 10'),
      true,
    ),
  ],
  evaluation: [
    row('eval_cases', 'Eval cases', 'info', 'Prompt and model changes are checked against these'),
    row('mode', 'Mode', 'seg', 'Shadow watches runs but decides nothing', named('shadow', 'live')),
    row('versions', 'Versions', 'info', 'Published versions of this agent'),
  ],
}

export function whereOptions(exec: string): Option[] {
  if (exec !== 'kroker') return named('Worktree · harness pool')
  return [
    { value: 'Kroker worker', label: 'Kroker worker' },
    { value: 'Docker', label: 'Docker', disabled: true },
    { value: 'E2B', label: 'E2B', disabled: true },
  ]
}

const SOURCE_WORDS: Record<FieldSource, string> = {
  company: 'company',
  instance: 'instance',
  project: 'project',
  role_file: 'role file',
  agent: 'agent',
  edited: 'edited',
}

export const sourceWord = (source: FieldSource | undefined): string =>
  source ? SOURCE_WORDS[source] : 'not set'

const OWN_LOOP = new Set([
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
])

/** Why a row does not apply to this agent, or null when it does. */
export function offReason(field: string, exec: string, kind: AgentKind): string | null {
  const code = groupOf(kind.template) === 'Change code'
  if (field === 'must_pass_tests' && !code) return 'Only for Change code'
  if (exec === 'kroker') return null
  if (OWN_LOOP.has(field)) return `${execName(exec)} runs its own loop`
  if (field === 'validation_retries') return 'Harness output is not schema-validated'
  if (field === 'prompt' && code && !kind.custom) {
    return 'Harness roles carry no prompt of ours: the code stage builds the task prompt from the contract'
  }
  return null
}

/** Why one option cannot be picked, or null when it can. */
export function disabledReason(field: string, value: unknown, template: string): string | null {
  const code = groupOf(template) === 'Change code'
  if (field === 'harness') {
    if (value === 'sdk') return 'SDK harness is planned'
    if (value === 'kroker') return code ? 'Kroker-run agents do not edit repos' : null
    return code
      ? null
      : 'Harness agents return a diff, not a typed verdict (deliverable schema planned)'
  }
  if (field === 'files' && value === 'write (own branch)' && !code) {
    return 'Only Change code agents write'
  }
  return null
}

const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b)

export function packMatches(values: Record<string, unknown>): string[] {
  return Object.keys(PACKS).filter((name) =>
    Object.entries(PACKS[name]).every(([field, value]) => same(values[field], value)),
  )
}

export interface Check {
  id: string
  title: string
  detail: string
  tone: 'failed' | 'waiting'
}

const CHECKS: Record<CheckId, Omit<Check, 'id'>> = {
  same_family_as_dev: {
    title: 'Same model family as dev',
    detail: 'A judge on dev’s weights tends to approve. Pick another family.',
    tone: 'failed',
  },
  thin_prompt: {
    title: 'Thin prompt',
    detail: 'No process, checklist or examples.',
    tone: 'waiting',
  },
  no_eval_cases: {
    title: 'No eval cases',
    detail: 'Prompt-gate cannot check changes to this agent.',
    tone: 'waiting',
  },
  cursor_enforces_no_access_rules: {
    title: 'Cursor enforces no access rules',
    detail: 'Refuses to run under strict containment; cost is unpriced.',
    tone: 'failed',
  },
  opencode_cannot_ask_a_person: {
    title: 'OpenCode cannot ask a person',
    detail: 'Escalate rules act as deny; native rules only.',
    tone: 'waiting',
  },
  no_budget: { title: 'No budget', detail: 'Only the project budget stops it.', tone: 'waiting' },
}

export function checks(ids: CheckId[], words?: number): Check[] {
  return ids.map((id) => {
    const known = CHECKS[id]
    if (!known) return { id, title: id, detail: '', tone: 'waiting' }
    const title =
      id === 'thin_prompt' && words !== undefined ? `${known.title} · ${words} words` : known.title
    return { id, ...known, title }
  })
}

export const wordCount = (text: string): number => text.split(/\s+/).filter(Boolean).length

/** The effective `agent.yaml` (v14 §8.4): a line only for a value that is known. */
export function effectiveYaml(
  name: string,
  project: string | null,
  values: Record<string, unknown>,
): string {
  const has = (key: string): boolean => values[key] !== undefined
  const on = (key: string): boolean => Boolean(values[key]) && values[key] !== 'off'
  const list = (value: unknown): string => `[${([] as unknown[]).concat(value).join(', ')}]`
  const lines = [`# agents/${name}/agent.yaml · effective${project ? ` in ${project}` : ''}`]
  const harness = has('harness') && values.harness !== 'kroker'
  lines.push(`kind: ${harness ? 'harness' : 'proposer'}`)
  if (harness && values.harness) lines.push(`harness: ${values.harness}`)
  if (has('model')) {
    lines.push(`model: ${has('source') ? `${values.source}:` : ''}${values.model}`)
  }
  if (has('fallback') && values.fallback !== 'none') lines.push(`fallback: ${values.fallback}`)
  if (on('thinking')) lines.push(`thinking: ${values.thinking}`)
  if (has('budget')) {
    const budget = values.budget === 'none' ? null : values.budget
    lines.push(`budget_usd: ${budget === null ? 'null' : String(budget).replace('$', '')}`)
  }
  for (const key of ['validation_retries', 'context_budget_tokens']) {
    if (has(key)) lines.push(`${key}: ${values[key]}`)
  }

  const memory: string[] = []
  if (has('banks')) memory.push(`  banks: ${values.banks}`)
  if (has('recall')) memory.push(`  recall: ${list(values.recall)}`)
  if (has('retain')) memory.push(`  retain: ${values.retain}`)
  if (on('notebook')) memory.push(`  notebook: ${values.notebook}`)
  if (memory.length) lines.push('memory:', ...memory)

  const access: string[] = []
  for (const key of ['files', 'shell', 'web']) {
    if (has(key)) access.push(`  ${key}: ${values[key]}`)
  }
  if (has('integrations')) access.push(`  integrations: ${list(values.integrations)}`)
  if (access.length) lines.push('access:', ...access)

  if (!harness) {
    const some = (key: string): boolean => on(key) && values[key] !== 'none'
    const capabilities = [
      on('self_review') && 'RefineOutput',
      on('reminders') && 'SystemReminders',
      on('injection_defence') && 'PromptInjectionDefender',
      on('tool_call_judge') && 'ToolCallJudge',
      some('loops') && `DetectLoops(${values.loops})`,
      some('compaction') && `Compaction(${values.compaction})`,
      on('conversation_search') && 'ConversationSearch',
      some('tool_budget') && 'ToolBudgets',
      some('repo_context') && 'RepoContext',
      Array.isArray(values.skills) && values.skills.length > 0 && 'Skills',
    ].filter((c): c is string => Boolean(c))
    if (capabilities.length) lines.push('capabilities:', ...capabilities.map((c) => `  - ${c}`))
  }

  if (typeof values.prompt === 'string') {
    lines.push(`instructions: instructions.md  # ${wordCount(values.prompt)} words`)
  } else if (groupOf(name) === 'Change code') {
    lines.push('instructions: none · built by the code stage')
  }
  return lines.join('\n')
}
