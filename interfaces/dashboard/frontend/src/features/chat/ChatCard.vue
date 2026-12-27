<script setup lang="ts">
import { computed } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { keyedRow } from '../../shared/keyedRow'
import { personName } from '../../shared/decisionModel'
import { clock } from './principalMark'

// T1504 (v14 §2.2; P:778-785): a Kroker card in the thread. Kroker proposes
// and the person confirms; nothing runs before that. The wire card carries
// kind, title, rows, state and who confirmed it. It carries no confirm
// label, no warning and no outcome note: the verb on the button comes from
// the kind (a closed list) and nothing else is invented (FR-X-018).

type Card = components['schemas']['Card']

const props = defineProps<{
  card: Card
  canConfirm: boolean
  busy?: boolean
  errorMessage?: string | null
}>()

const emit = defineEmits<{
  confirm: [cardId: string]
  cancel: [cardId: string]
}>()

// The card's name when the wire sends no title, and the verb on its button.
const KIND_NAMES: Record<Card['kind'], string> = {
  queue_work: 'Queue work',
  create_graph: 'Create graph',
  save_version: 'Save version',
  approve_deny_tool: 'Approve / deny tool',
  apply_proposal: 'Apply proposal',
  navigate: 'Navigate',
}
// The verb on the button, per kind. FR-CHT-002 fixes apply_proposal's only
// confirm; FR-CHT-003 leaves the tool card out of confirming altogether: it
// is the surface of the routed tool.escalation decision and is answered on
// its decision card (FR-DEC-015).
const CONFIRM_LABELS: Partial<Record<Card['kind'], string>> = {
  queue_work: 'Queue run',
  create_graph: 'Create',
  save_version: 'Save',
  apply_proposal: 'Measure on benchmark',
  navigate: 'Open',
}
const ANSWERED_ON_ITS_DECISION: ReadonlySet<Card['kind']> = new Set<Card['kind']>([
  'approve_deny_tool',
])

const title = computed(
  () => decodeClassB(props.card.title ?? '') || KIND_NAMES[props.card.kind] || props.card.kind,
)

// The wire carries no keys (CR-FE-03): a row written "Key: value" splits.
const rows = computed(() => props.card.rows.map((row) => keyedRow(decodeClassB(row))))

const confirmLabel = computed(() => CONFIRM_LABELS[props.card.kind] ?? 'Confirm')

const pending = computed(
  () =>
    props.card.state === 'proposed' &&
    props.canConfirm &&
    !ANSWERED_ON_ITS_DECISION.has(props.card.kind),
)

const confirmedText = computed(() => {
  const by = props.card.confirmed_by
  const when = props.card.confirmed_at ? ` · ${clock(props.card.confirmed_at)}` : ''
  return by ? `✓ Confirmed by ${personName(by)}${when}` : `✓ Confirmed${when}`
})
</script>

<template>
  <article
    class="chat-card"
    :class="{ 'is-confirmed': card.state === 'confirmed', 'is-failed': !!errorMessage }"
    data-testid="chat-card"
  >
    <div class="chat-card-title" data-testid="chat-card-title">{{ title }}</div>

    <div class="chat-card-rows">
      <div v-for="(row, n) in rows" :key="n" class="chat-card-row" data-testid="chat-card-row">
        <span class="chat-card-row-key" data-testid="chat-card-row-key">{{ row.k }}</span>
        <span class="chat-card-row-value" data-testid="chat-card-row-value">{{ row.v }}</span>
      </div>
    </div>

    <div v-if="errorMessage" class="chat-card-strip is-failed" data-testid="chat-card-error">
      ✕ {{ errorMessage }}
    </div>

    <div v-if="pending" class="chat-card-actions" data-testid="chat-card-actions">
      <button
        type="button"
        class="chat-card-btn is-primary"
        data-testid="chat-card-confirm"
        :disabled="busy"
        @click="emit('confirm', card.id)"
      >
        {{ confirmLabel }}
      </button>
      <button
        type="button"
        class="chat-card-btn"
        data-testid="chat-card-cancel"
        :disabled="busy"
        @click="emit('cancel', card.id)"
      >
        Cancel
      </button>
    </div>
    <div
      v-else-if="card.state === 'confirmed'"
      class="chat-card-strip is-confirmed"
      data-testid="chat-card-confirmed"
    >
      {{ confirmedText }}
    </div>
    <div
      v-else-if="card.state === 'cancelled'"
      class="chat-card-strip is-cancelled"
      data-testid="chat-card-cancelled"
    >
      Cancelled
    </div>
  </article>
</template>

<style scoped>
.chat-card {
  max-width: 560px;
  box-sizing: border-box;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-10);
  background: var(--ground-canvas);
  overflow: hidden;
  color: var(--ink-primary);
}

.chat-card.is-confirmed {
  border-color: var(--status-done);
}

.chat-card.is-failed {
  border-color: var(--status-failed);
}

.chat-card-title {
  padding: 10px 12px 4px;
  font-size: var(--text-md);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.chat-card-rows {
  padding: 0 12px 8px;
}

.chat-card-row {
  display: flex;
  gap: 10px;
  padding: 3px 0;
  font-size: var(--text-sm);
}

.chat-card-row-key {
  flex: none;
  width: 72px;
  color: var(--ink-muted);
}

.chat-card-row-value {
  flex: 1;
  min-width: 0;
  font-family: var(--font-mono);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.chat-card-actions {
  display: flex;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--line);
  background: var(--ground-shell);
}

.chat-card-btn {
  cursor: pointer;
  padding: 6px 13px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
}

.chat-card-btn.is-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}

.chat-card-btn:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.chat-card-strip {
  padding: 8px 12px;
  border-top: 1px solid var(--line);
  background: var(--ground-shell);
  font-size: var(--text-sm);
}

.chat-card-strip.is-confirmed {
  color: var(--status-done);
}

.chat-card-strip.is-cancelled {
  color: var(--ink-muted);
}

.chat-card-strip.is-failed {
  color: var(--status-failed);
}
</style>
