<script setup lang="ts">
import { computed } from 'vue'
import { DecisionCard } from '@kroker/ui'
import type { CardAction, CardDetail, CardField } from '@kroker/ui'
import type { components } from '../api/generated/control-plane/schema'
import { decodeClassB } from './classB'
import { noteOf, outcomeOf } from './decisionCopy'

// T1602 (v14 §3): the decision detail, for the Inbox and the chat. This maps
// the wire Decision onto the design system's presentational card; the card
// itself knows no domain type.

type Decision = components['schemas']['Decision']
type Principal = components['schemas']['Principal']

const props = withDefaults(
  defineProps<{
    decision: Decision
    canJudge: boolean
    busy?: boolean
    error?: string | null
    lateNotice?: string | null
  }>(),
  {
    busy: false,
    error: null,
    lateNotice: null,
  },
)

const emit = defineEmits<{
  answer: [
    payload: {
      decisionId: string
      version: number
      outcome: string
      text?: string
      thawTests?: boolean
    },
  ]
  'open-chat': [threadId: string]
}>()

function nameOf(person: Principal): string {
  return person.display_name ?? person.id
}

const isOpen = computed(() => props.decision.state === 'open' && !props.decision.answered)
const showControls = computed(() => props.canJudge && isOpen.value)
const hasTextOption = computed(() => props.decision.answers.some((a) => a.requires_text))
const isTask = computed(() => props.decision.kind === 'gate.task')

const waiting = computed(() => {
  const people = props.decision.waiting_on
  if (people.length === 0) return `No one holds ${props.decision.routed_role}`
  return `Waiting on ${people.map(nameOf).join(', ')}`
})

// A decided card waits on no one and has no deadline to miss: both lines
// belong to an open decision only.
const deadline = computed(() =>
  isOpen.value && props.decision.no_answer_deadline
    ? `No-answer deadline: ${props.decision.no_answer_deadline}`
    : undefined,
)

// A wire fact is a zone and one line of text. "Key: value" reads as a key
// and a value; anything else fills the value cell on its own.
const KEYED = /^([^:]{1,40}): (.+)$/s
const fields = computed<CardField[]>(() =>
  props.decision.facts.map((fact) => {
    const text = decodeClassB(fact.text)
    const keyed = KEYED.exec(text)
    return keyed
      ? { k: keyed[1], v: keyed[2], zone: fact.zone }
      : { k: '', v: text, zone: fact.zone }
  }),
)

function variantOf(label: string, first: boolean): CardAction['variant'] {
  if (/^(Reject|Deny|Stop)/.test(label)) return 'danger'
  return first ? 'primary' : 'default'
}

const actions = computed<CardAction[]>(() =>
  showControls.value
    ? props.decision.answers.map((answer, n) => ({
        id: answer.id,
        label: answer.label,
        title: outcomeOf(props.decision.kind, answer.label),
        variant: variantOf(answer.label, n === 0),
        needsText: answer.requires_text,
        hook: `decision-answer-${answer.id}`,
      }))
    : [],
)

const text = computed(() =>
  showControls.value && hasTextOption.value
    ? {
        label: props.decision.kind === 'clarify' ? 'Your answer' : 'Guidance',
        hint: 'Answer in plain words',
        value: '',
        required: true,
      }
    : undefined,
)

const toggle = computed(() =>
  showControls.value && isTask.value
    ? { label: 'Let the agent edit the locked tests', value: false }
    : undefined,
)

const details = computed<CardDetail[]>(() => {
  const t = props.decision.technical
  // `raw` is required by the contract; a partial block must still not take
  // the view down with it.
  const raw = Object.entries(t.raw ?? {}).map(([k, v]) => ({
    k,
    v: typeof v === 'string' ? v : JSON.stringify(v),
  }))
  return [
    { k: 'type', v: t.type },
    { k: 'run', v: t.run },
    { k: 'node', v: t.node },
    { k: 'schema', v: t.schema },
    { k: 'policy', v: t.policy_text },
    ...raw,
  ]
})

const answered = computed(() => {
  const record = props.decision.answered
  if (isOpen.value || !record) return undefined
  // The line names the answer as the person read it on the button; an
  // outcome that matches no answer on the wire shows as it came.
  const label = props.decision.answers.find((a) => a.id === record.outcome)?.label ?? record.outcome
  return `${nameOf(record.principal)} decided · ${label}`
})

const HOOKS = {
  kicker: 'decision-kind-label',
  title: 'decision-title',
  lead: 'decision-lead',
  fields: 'decision-facts',
  text: 'decision-guidance-input',
  toggle: 'decision-thaw-checkbox',
  openChat: 'decision-open-chat',
  detailsToggle: 'decision-technical',
  answered: 'decision-answered',
}

function onAct(id: string, draft: string, thaw: boolean): void {
  if (!showControls.value || props.busy) return
  const trimmed = draft.trim()
  emit('answer', {
    decisionId: props.decision.id,
    version: props.decision.version,
    outcome: id,
    ...(trimmed.length > 0 ? { text: trimmed } : {}),
    ...(isTask.value ? { thawTests: thaw } : {}),
  })
}

function openChat(): void {
  if (props.decision.chat) emit('open-chat', props.decision.chat)
}
</script>

<template>
  <div class="p7-decision-card" data-testid="p7-decision-card">
    <div v-if="lateNotice" class="banner late" data-testid="decision-late-notice">
      {{ lateNotice }}
    </div>
    <div v-if="error" class="banner error" data-testid="decision-error-banner">{{ error }}</div>
    <DecisionCard
      :key="decision.id"
      :kicker="decision.label"
      :schema="decision.technical.schema ?? ''"
      :title="decodeClassB(decision.title)"
      :where="`${decision.project.name} · ${decision.work_item ?? decision.run_id}`"
      :lead="decodeClassB(decision.lead)"
      :waiting="isOpen ? waiting : undefined"
      :deadline="deadline"
      :fields="fields"
      :text="text"
      :toggle="toggle"
      :actions="actions"
      :note="showControls ? noteOf(decision.kind) : undefined"
      :chat="decision.chat ?? undefined"
      :also-sent="
        decision.also_sent_to.length > 0
          ? `Also sent to ${decision.also_sent_to.map(nameOf).join(', ')}`
          : undefined
      "
      :details="details"
      :answered="answered"
      :busy="busy"
      :hooks="HOOKS"
      @act="onAct"
      @open-chat="openChat"
    />
  </div>
</template>

<style scoped>
.p7-decision-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.banner {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  border: 1px solid var(--line-strong);
  font-size: var(--text-sm);
}

.banner.error {
  border-color: var(--status-failed);
  color: var(--status-failed);
}

.banner.late {
  border-color: var(--status-waiting);
  color: var(--status-waiting);
}
</style>
