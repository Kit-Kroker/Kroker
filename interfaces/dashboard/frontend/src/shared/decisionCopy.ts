// What each decision button does, in plain words (v14 §3, both tables). The
// wire gives a button an id and a label and no consequence, so the console
// carries this copy, keyed by kind and exact label. A label with no entry
// (a kind the table does not know, or a label with a variable part) shows no
// consequence at all: absent, never invented (FR-X-018).

type Decision = import('../api/generated/control-plane/schema').components['schemas']['Decision']

const NO_ANSWER = 'No answer = Deny.'

const REVIEW: Record<string, string> = {
  approve: 'the run goes on',
  'revise with guidance': 'the step is redone with your text',
  reject: 'the run stops at this gate',
}

const OUTCOMES: Record<string, Record<string, string>> = {
  'tool.escalation': {
    'allow once': 'the deferred call runs in the same session',
    deny: 'a refusal goes back to the agent',
  },
  'gate.task': {
    approve: 'accept the task',
    'revise with guidance': 'the agent tries again with your text',
    reject: 'the task is quarantined and the run fails',
  },
  budget: {
    'add $10': 'raises the ceiling by one increment',
    'stop the run': 'the run ends here',
  },
  'gate.architecture': REVIEW,
  'gate.plan': REVIEW,
  clarify: { 'send answer': 'your answer goes back to the agent that asked' },
  'lab.finalists': {
    'approve both': 'Kroker runs the hidden set and writes scores',
    hold: 'nothing runs today',
  },
  'swarm.checks_undecided': {
    'not part of the contract': 'the criterion is verified by the person',
    'keep the old order': 'a task goes to the board',
  },
  'agent.risky_action': {
    'allow once': 'this call only',
    deny: 'the agent gets a refusal',
  },
  'brain.revert_protected': {
    revert: 'a new version restores the text',
    'keep the edit': 'the requester is told',
  },
}

const DEFAULT_IS_DENY = new Set<Decision['kind']>(['tool.escalation', 'agent.risky_action'])

export function outcomeOf(kind: Decision['kind'], label: string): string {
  return OUTCOMES[kind]?.[label.trim().toLowerCase()] ?? ''
}

/** The line under the outcomes, for kinds where silence means refusal. */
export function noteOf(kind: Decision['kind']): string | undefined {
  return DEFAULT_IS_DENY.has(kind) ? NO_ANSWER : undefined
}
