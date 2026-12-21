<script setup lang="ts">
import { computed } from 'vue'
import { DecisionCard } from '@kroker/ui'
import type { CardAction, CardDetail, CardField } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { proposalStateLabel, proposalTitle, proposalVerdictLabel } from './proposalCopy'

// T1603 (v14 §3 "Proposals"): a proposal's detail. The prototype draws it
// on the decision card's anatomy, so this is a second mapper onto the
// design-system card: the state beside the kind, Now / Proposed / Why, the
// measurement's rows, the buttons the state allows and the foot. Apply is
// offered only for a measured proposal (FR-DEC-043).

type Proposal = components['schemas']['Proposal']

const props = withDefaults(
  defineProps<{
    proposal: Proposal
    canAct: boolean
    busy?: boolean
    error?: string | null
  }>(),
  { busy: false, error: null },
)

const emit = defineEmits<{
  measure: [proposalId: string]
  apply: [proposalId: string]
  dismiss: [proposalId: string]
}>()

const DASH = '—'
const WHERE = 'Suggested by the retro after recent runs'
const FOOT =
  'One change per measurement: the benchmark runs this change alone against the live ' +
  'version, so the result is not confounded. Apply creates a new version that goes through ' +
  'prompt-gate like any PR; nothing changes before that.'
const COST_SUFFIX = ' · applying adds cost without a measured gain'

const side = (value: number | null): string => (value === null ? DASH : String(value))

// Now, Proposed and Why are prose and keep their line breaks. A measured
// proposal then shows what the benchmark found, one row per metric, and
// the verdict; a verdict other than helped says what applying would cost.
const fields = computed<CardField[]>(() => {
  const proposal = props.proposal
  const rows: CardField[] = [
    { k: 'Now', v: decodeClassB(proposal.now), pre: true },
    { k: 'Proposed', v: decodeClassB(proposal.proposed), pre: true },
    { k: 'Why', v: decodeClassB(proposal.why), pre: true },
  ]
  const measured = proposal.state === 'measured' || proposal.state === 'applied'
  if (!measured) return rows
  for (const metric of proposal.metrics) {
    rows.push({
      k: `measured · ${metric.metric}`,
      v: `${side(metric.before)}  →  ${side(metric.after)}`,
    })
  }
  const label = proposalVerdictLabel(proposal.verdict)
  rows.push({ k: 'verdict', v: proposal.verdict === 'helped' ? label : `${label}${COST_SUFFIX}` })
  return rows
})

const details = computed<CardDetail[]>(() => [
  { k: 'target', v: props.proposal.definition_change },
  {
    k: 'basis',
    v: props.proposal.measurement_run_id
      ? `run ${props.proposal.measurement_run_id}`
      : 'not measured',
  },
  { k: 'source', v: 'retro pass' },
])

// Only what the state allows: measure an unmeasured proposal, apply a
// measured one, dismiss either. Nothing to press in between or after.
const actions = computed<CardAction[]>(() => {
  if (!props.canAct) return []
  const dismiss: CardAction = {
    id: 'dismiss',
    label: 'Dismiss',
    title: '',
    variant: 'default',
    hook: 'proposal-dismiss-btn',
  }
  if (props.proposal.state === 'not_measured') {
    return [
      {
        id: 'measure',
        label: 'Measure on benchmark',
        title: '',
        variant: 'primary',
        hook: 'proposal-measure-btn',
      },
      dismiss,
    ]
  }
  if (props.proposal.state === 'measured') {
    return [
      {
        id: 'apply',
        label: 'Apply as new version',
        title: '',
        variant: props.proposal.verdict === 'helped' ? 'primary' : 'default',
        hook: 'proposal-apply-btn',
      },
      dismiss,
    ]
  }
  return []
})

function onAct(id: string): void {
  if (id === 'measure') emit('measure', props.proposal.id)
  else if (id === 'apply') emit('apply', props.proposal.id)
  else if (id === 'dismiss') emit('dismiss', props.proposal.id)
}
</script>

<template>
  <div class="proposal-detail" data-testid="inbox-proposal-detail">
    <div v-if="error" class="banner" data-testid="proposal-error">{{ error }}</div>
    <DecisionCard
      :key="proposal.id"
      kicker="Proposal"
      :schema="proposalStateLabel(proposal)"
      :title="proposalTitle(proposal)"
      :where="WHERE"
      :fields="fields"
      :actions="actions"
      :details="details"
      :foot="FOOT"
      :busy="busy"
      @act="onAct"
    />
  </div>
</template>

<style scoped>
.proposal-detail {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.banner {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--status-failed);
  color: var(--status-failed);
  font-size: var(--text-sm);
}
</style>
