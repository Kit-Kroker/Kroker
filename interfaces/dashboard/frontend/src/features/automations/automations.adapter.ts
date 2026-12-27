// The automations screen's labels (v14 §11; FR-AUT-004..007, FR-X-018).

import type { components } from '../../api/generated/control-plane/schema'
import { costLabel } from '../../shared/cost'

type Automation = components['schemas']['Automation']
type RunCard = components['schemas']['RunCard']

const TRACKER_TRIGGER: Record<string, string> = {
  linear: 'Linear label',
  github: 'GitHub label · mention',
  slack: 'Slack mention',
  sentry: 'Sentry issue',
}

export function triggerLabel(trigger: Automation['trigger']): string {
  if (trigger.kind === 'schedule') return trigger.schedule ?? 'scheduled'
  if (trigger.kind === 'tracker') {
    if (!trigger.tracker) return 'tracker'
    return TRACKER_TRIGGER[trigger.tracker] ?? trigger.tracker
  }
  // The set of kinds is open (FR-AUT-003).
  return String(trigger.kind)
}

export function thenLabel(action: Automation['action'], mode: Automation['mode']): string {
  if (action.kind === 'agent') return `agent ${action.agent ?? 'not recorded'} · ${mode}`
  return `pipeline ${action.pipeline ?? 'not recorded'}`
}

export function runAsLabel(runAs: string, meId: string | undefined): string {
  if (runAs === 'kroker') return 'Kroker service'
  return runAs === meId ? 'Me' : runAs
}

/** `undefined` is a list that was not read, which is not the same as no runs. */
export function lastRunLabel(runs: RunCard[] | undefined): string {
  if (!runs) return 'not recorded'
  if (runs.length === 0) return 'not run yet'
  const last = runs.reduce((a, b) => (Date.parse(b.started_at) > Date.parse(a.started_at) ? b : a))
  return typeof last.cost_usd === 'number'
    ? `${last.outcome} · ${costLabel(last.cost_usd)}`
    : last.outcome
}
