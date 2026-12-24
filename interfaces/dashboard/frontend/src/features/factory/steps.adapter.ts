// What the simple view says about a step (v14 §7.3–§7.5; FR-FAC-011..015).
// The wire carries a key, a role, two flags and a gate; the names, purposes
// and refusals are the product's words for the shipped keys.
import type { components } from '../../api/generated/control-plane/schema'

type Step = components['schemas']['Pipeline']['stages'][number]['steps'][number]

export interface StepInfo {
  name: string
  purpose: string
  kind: 'agent' | 'auto' | 'input'
  roles: string[]
  doneBy: string
  memory: string
  loop: boolean
  mark: string
}

type Entry = Partial<StepInfo> & Pick<StepInfo, 'name' | 'purpose' | 'kind'>

const MEMORY = 'Reads project memory'

const STEPS: Record<string, Entry> = {
  intake: {
    name: 'Intake',
    kind: 'auto',
    purpose: 'Reads the request and decides whether the code needs mapping first.',
  },
  context: {
    name: 'Map the code',
    kind: 'auto',
    mark: 'only for existing repos',
    purpose: 'Maps the existing repository so later steps know where things live.',
  },
  research: {
    name: 'Research',
    kind: 'agent',
    roles: ['research'],
    memory: 'Reads leads only',
    purpose: 'Looks things up and writes a brief; every quote is checked against its page.',
  },
  clarify: {
    name: 'Clarify',
    kind: 'agent',
    roles: ['clarify'],
    memory: MEMORY,
    purpose: 'Turns the request into requirements and asks what it cannot work out.',
  },
  architecture: {
    name: 'Architecture',
    kind: 'agent',
    roles: ['architect'],
    loop: true,
    memory: MEMORY,
    purpose: 'Writes the architecture spec: what changes, where and why.',
  },
  plan: {
    name: 'Plan',
    kind: 'agent',
    roles: ['planner'],
    loop: true,
    memory: MEMORY,
    purpose: 'Splits the spec into tasks, each with the tests that prove it.',
  },
  'plan-check': {
    name: 'Plan check',
    kind: 'auto',
    purpose: 'Checks the plan is complete before any code is written.',
  },
  'seed.spec': { name: 'Fixed spec', kind: 'input', purpose: 'Uses a spec written in advance.' },
  'seed.plan': { name: 'Fixed plan', kind: 'input', purpose: 'Uses a plan written in advance.' },
  code: {
    name: 'Code',
    kind: 'agent',
    roles: ['dev', 'reviewer', 'qa'],
    purpose:
      'Writes code task by task; each task is tested and reviewed, with up to 2 fix attempts.',
  },
  analyze: {
    name: 'Analyze',
    kind: 'auto',
    purpose: 'Lint, security scan, build and coverage on the result.',
  },
  merge: { name: 'Merge', kind: 'auto', purpose: 'Opens the pull request and waits for approval.' },
  deploy: { name: 'Deploy', kind: 'auto', purpose: 'Deploys the merged change.' },
}

const ALIASES: Record<string, string> = {
  architect: 'architecture',
  map: 'context',
  'seed-spec': 'seed.spec',
  'seed-plan': 'seed.plan',
}

function normal(key: string): string {
  const dashed = key.replace(/_/g, '-')
  return ALIASES[dashed] ?? dashed
}

export function stepInfo(key: string): StepInfo {
  const known = STEPS[normal(key)]
  const entry: Entry = known ?? { name: key, purpose: '', kind: 'agent' }
  const doneBy = { auto: 'Automatic', input: 'Your input', agent: '' }[entry.kind]
  return { roles: [], doneBy, memory: '', loop: false, mark: '', ...entry }
}

const REFUSALS: Record<string, string> = {
  intake: 'Intake is a fixed entry step.',
  clarify: 'Architecture needs its output.',
  architecture: 'Plan needs its output.',
  plan: 'Code needs its output.',
  code: 'Analyze and Merge need its output.',
  merge: 'Deploy needs its output.',
  deploy: 'Deploy is a fixed terminal step.',
}

export function removeRefusal(step: { key: string; fixed?: boolean }): string | null {
  const reason = REFUSALS[normal(step.key)] ?? (step.fixed ? 'This step is fixed.' : null)
  return reason && `${reason} Use another pipeline instead.`
}

export function roleLabel(role: string): string {
  const words = role.replace(/_/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

export function gateBadge(step: Pick<Step, 'gate'>, decider: string | undefined): string {
  const gate = step.gate
  if (!gate || gate.policy === 'never_asks') return ''
  const who = decider
    ? roleLabel(decider)
    : gate.deciding_role === 'person'
      ? 'a person'
      : roleLabel(gate.deciding_role)
  return `✋ ${who}${gate.policy === 'asks_if_unsure' ? ' · if unsure' : ''}`
}

const DECISIONS: Record<string, string> = {
  architecture: 'gate.architecture',
  plan: 'gate.plan',
  merge: 'gate.merge',
  deploy: 'gate.deploy',
  clarify: 'clarify',
}

export function decisionKind(key: string): string | null {
  return DECISIONS[normal(key)] ?? null
}
