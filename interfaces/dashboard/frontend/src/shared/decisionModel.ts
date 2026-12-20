// The display primitives two cards share: the Inbox detail card
// (P7DecisionCard) and the thread's decision card (ChatDecisionCard). Pure
// functions over the Decision wire type; nothing renders here.

import type { components } from '../api/generated/control-plane/schema'
import { decodeClassB } from './classB'
import { keyedRow, type KeyedRow } from './keyedRow'

type Decision = components['schemas']['Decision']
type Principal = components['schemas']['Principal']

export function personName(person: Principal): string {
  return person.display_name ?? person.id
}

/** Each wire fact as a key/value row, keeping its zone. */
export function factRows(decision: Decision): Array<KeyedRow & { zone: 'agent' | 'system' }> {
  return decision.facts.map((fact) => ({
    ...keyedRow(decodeClassB(fact.text)),
    zone: fact.zone,
  }))
}

/** The first answer is primary; Reject, Deny and Stop are danger. */
export function actionVariant(label: string, first: boolean): 'primary' | 'default' | 'danger' {
  if (/^(Reject|Deny|Stop)/.test(label)) return 'danger'
  return first ? 'primary' : 'default'
}

/** Who the decision waits on, or the role nobody holds. */
export function waitingText(decision: Decision): string {
  const people = decision.waiting_on
  return people.length > 0
    ? `Waiting on ${people.map(personName).join(', ')}`
    : `No one holds ${decision.routed_role}`
}

/**
 * The answer as the person read it on the button; the raw outcome when the
 * wire lists no answer with that id.
 */
export function decidedLabel(decision: Decision, outcome: string): string {
  return decision.answers.find((a) => a.id === outcome)?.label ?? outcome
}
