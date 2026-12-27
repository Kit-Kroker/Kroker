<script setup lang="ts">
import { computed, ref } from 'vue'
import { ToggleSwitch } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { decodeClassB } from '../../shared/classB'
import {
  actionVariant,
  decidedLabel,
  factRows,
  personName,
  waitingText,
} from '../../shared/decisionModel'
import { clock } from './principalMark'

// T1504 (v14 §2.2; P:789-799): a decision card in the thread. It mirrors the
// Inbox card in short: the kind and who it is for, the title, two rows and
// the answering controls; once answered it says who decided and when. The
// first answer on any surface wins, so the payload is the Inbox card's.

type Decision = components['schemas']['Decision']

const props = withDefaults(
  defineProps<{
    decision: Decision
    canJudge: boolean
    busy?: boolean
    error?: string | null
  }>(),
  { busy: false, error: null },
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
}>()

const auth = useAuthStore()

const isOpen = computed(() => props.decision.state === 'open' && !props.decision.answered)
const showControls = computed(() => props.canJudge && isOpen.value)
const hasTextOption = computed(() => props.decision.answers.some((a) => a.requires_text))
const isTask = computed(() => props.decision.kind === 'gate.task')

// "for ‹role› · ‹names›", or the role nobody holds.
const forText = computed(() => {
  const decision = props.decision
  return decision.waiting_on.length > 0
    ? `for ${decision.routed_role} · ${decision.waiting_on.map(personName).join(', ')}`
    : waitingText(decision)
})

const me = computed(() => auth.me?.principal.id)
const forMe = computed(
  () =>
    me.value !== undefined && props.decision.waiting_on.some((person) => person.id === me.value),
)

// The thread card shows two rows; the Inbox card has them all.
const rows = computed(() => factRows(props.decision).slice(0, 2))

const draft = ref('')
const toggleOn = ref(false)

const actions = computed(() =>
  props.decision.answers.map((answer, n) => ({
    id: answer.id,
    label: answer.label,
    variant: actionVariant(answer.label, n === 0),
    needsText: answer.requires_text,
  })),
)

function disabled(a: { needsText: boolean }): boolean {
  return props.busy || (a.needsText && draft.value.trim() === '')
}

function act(a: { id: string; needsText: boolean }): void {
  if (disabled(a)) return
  const text = draft.value.trim()
  emit('answer', {
    decisionId: props.decision.id,
    version: props.decision.version,
    outcome: a.id,
    ...(text.length > 0 ? { text } : {}),
    ...(isTask.value ? { thawTests: toggleOn.value } : {}),
  })
}

// The track and its label are one control, as in the Inbox card.
function onToggleRow(e: MouseEvent): void {
  if (props.busy || (e.target as Element).closest('button')) return
  toggleOn.value = !toggleOn.value
}

const decidedText = computed(() => {
  const record = props.decision.answered
  if (isOpen.value || !record) return ''
  const when = record.at ? ` · ${clock(record.at)}` : ''
  return `✓ ${personName(record.principal)} decided · ${decidedLabel(props.decision, record.outcome)}${when}`
})
</script>

<template>
  <article
    class="chat-decision-card"
    :class="isOpen ? 'is-open' : 'is-closed'"
    data-testid="chat-decision-card"
  >
    <div class="head">
      <span class="kicker" data-testid="chat-decision-kicker">{{ decision.label }}</span>
      <span class="grow"></span>
      <span class="for" :class="{ 'is-for-me': forMe }" data-testid="chat-decision-for">{{
        forText
      }}</span>
    </div>
    <div class="title" data-testid="chat-decision-title">{{ decodeClassB(decision.title) }}</div>
    <div class="rows">
      <div v-for="(row, n) in rows" :key="n" class="row" data-testid="chat-decision-row">
        <span class="row-key" data-testid="chat-decision-row-key">{{ row.k }}</span>
        <span class="row-value" data-testid="chat-decision-row-value">{{ row.v }}</span>
      </div>
    </div>

    <div v-if="showControls" class="footer" data-testid="chat-decision-footer">
      <input
        v-if="hasTextOption"
        v-model="draft"
        class="answer"
        type="text"
        data-testid="decision-guidance-input"
        :aria-label="decision.kind === 'clarify' ? 'Your answer' : 'Guidance'"
        placeholder="Answer in plain words"
        :disabled="busy"
      />
      <div
        v-if="isTask"
        class="toggle-row"
        :class="{ 'is-busy': busy }"
        data-testid="card-toggle"
        @click="onToggleRow"
      >
        <ToggleSwitch
          v-model="toggleOn"
          label="Let the agent edit the locked tests"
          :disabled="busy"
          data-testid="decision-thaw-checkbox"
        />
        <span class="toggle-label" data-testid="card-toggle-label">
          Let the agent edit the locked tests
        </span>
      </div>
      <div v-if="error" class="error" data-testid="decision-error-banner">✕ {{ error }}</div>
      <div class="actions">
        <button
          v-for="a in actions"
          :key="a.id"
          type="button"
          class="btn"
          :class="`action-${a.variant}`"
          :data-testid="`decision-answer-${a.id}`"
          :disabled="disabled(a)"
          @click="act(a)"
        >
          {{ a.label }}
        </button>
      </div>
    </div>
    <div v-else-if="decidedText" class="decided" data-testid="chat-decision-decided">
      {{ decidedText }}
    </div>
  </article>
</template>

<style scoped>
.chat-decision-card {
  max-width: 560px;
  box-sizing: border-box;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-canvas);
  overflow: hidden;
  color: var(--ink-primary);
}

.chat-decision-card.is-open {
  border-color: var(--status-waiting);
}

.head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px 0;
  font-size: var(--text-xs);
}

.kicker {
  font-weight: 600;
  color: var(--status-waiting);
}

.grow {
  flex: 1;
}

.for {
  color: var(--ink-muted);
}

.for.is-for-me {
  color: var(--status-waiting);
}

.title {
  padding: 6px 12px 4px;
  font-size: var(--text-md);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.rows {
  padding: 0 12px 10px;
}

.row {
  display: flex;
  gap: 10px;
  padding: 3px 0;
  font-size: var(--text-sm);
}

.row-key {
  flex: none;
  width: 84px;
  color: var(--ink-muted);
}

.row-value {
  flex: 1;
  min-width: 0;
  font-family: var(--font-mono);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.footer {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--line);
  background: var(--ground-shell);
}

.answer {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  padding: 7px 10px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
  outline: none;
}

.answer:focus {
  border-color: var(--ink-secondary);
}

.toggle-row {
  display: flex;
  align-items: center;
  gap: 10px;
  align-self: flex-start;
  font-size: var(--text-md);
  color: var(--ink-secondary);
}

.toggle-label {
  cursor: pointer;
}

.toggle-row.is-busy .toggle-label {
  cursor: not-allowed;
}

.error {
  font-size: var(--text-sm);
  color: var(--status-failed);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.btn {
  cursor: pointer;
  padding: 6px 13px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
}

.btn:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.action-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.action-danger {
  border-color: var(--status-failed);
  color: var(--status-failed);
}

.decided {
  padding: 8px 12px;
  border-top: 1px solid var(--line);
  background: var(--ground-shell);
  font-size: var(--text-sm);
  color: var(--status-done);
}
</style>
