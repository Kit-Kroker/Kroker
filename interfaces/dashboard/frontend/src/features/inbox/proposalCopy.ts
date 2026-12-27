// What the Inbox says about a proposal: its title, its state and its
// verdict (v14 §3 "Proposals"; FR-DEC-040). Shared by the list rows and the
// detail, so the two can never disagree.

import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { resolveOpenEnum } from '../../shared/openEnum'

type Proposal = components['schemas']['Proposal']

const VERDICT_LABELS: Readonly<Record<string, string>> = {
  helped: 'helped',
  hurt: 'hurt',
  no_observed_effect: 'no observed effect',
  confounded: 'confounded',
}

/** The verdict in words; a verdict the build does not know shows as it came (FR-X-016). */
export function proposalVerdictLabel(verdict: Proposal['verdict']): string {
  return verdict ? resolveOpenEnum(verdict, VERDICT_LABELS).label : 'done'
}

/** The first line of the published proposal, or the change it names when that is empty. */
export function proposalTitle(proposal: Proposal): string {
  const firstLine = decodeClassB(proposal.proposed).split('\n')[0]?.trim()
  return firstLine || proposal.definition_change
}

export function proposalStateLabel(proposal: Proposal): string {
  if (proposal.state === 'not_measured') return 'Not measured yet'
  if (proposal.state === 'measuring') return 'Measuring…'
  if (proposal.state === 'measured') return `Measured · ${proposalVerdictLabel(proposal.verdict)}`
  if (proposal.state === 'applied') {
    return `Applied · ${proposal.applied_version ?? 'new version'}`
  }
  return 'Dismissed'
}
