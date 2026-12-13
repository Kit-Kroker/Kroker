<script setup lang="ts">
import { computed } from 'vue'
import { TrustZoneFrame } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'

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

const KIND_LABELS: Record<Card['kind'], string> = {
  queue_work: 'Queue work',
  create_graph: 'Create graph',
  save_version: 'Save version',
  approve_deny_tool: 'Approve / deny tool',
  apply_proposal: 'Apply proposal',
  navigate: 'Navigate',
}

const kindLabel = computed(() => KIND_LABELS[props.card.kind] ?? props.card.kind)

const confirmLabel = computed(() =>
  props.card.kind === 'apply_proposal' ? 'Measure on benchmark' : 'Confirm',
)

const unsavedGraphWarning = computed(
  () =>
    props.card.state === 'proposed' &&
    (props.card.kind === 'create_graph' || props.card.kind === 'save_version'),
)

const confirmedByName = computed(
  () => props.card.confirmed_by?.display_name ?? props.card.confirmed_by?.id ?? 'a person',
)

function onConfirm(): void {
  emit('confirm', props.card.id)
}

function onCancel(): void {
  emit('cancel', props.card.id)
}
</script>

<template>
  <TrustZoneFrame zone="agent" :label="kindLabel" class="chat-card" data-testid="chat-card">
    <div class="chat-card-inner">
      <div class="chat-card-title" data-testid="chat-card-title">
        {{ decodeClassB(card.title ?? kindLabel) }}
      </div>

      <ul v-if="card.rows.length > 0" class="chat-card-rows">
        <li v-for="(row, idx) in card.rows" :key="idx" class="chat-card-row">
          {{ decodeClassB(row) }}
        </li>
      </ul>

      <p v-if="unsavedGraphWarning" class="chat-card-warning" data-testid="chat-card-warning">
        This graph is not saved yet
      </p>

      <p v-if="errorMessage" class="chat-card-error" data-testid="chat-card-error">
        {{ errorMessage }}
      </p>

      <div
        v-if="card.state === 'proposed' && canConfirm"
        class="chat-card-actions"
        data-testid="chat-card-actions"
      >
        <button
          type="button"
          class="btn-primary"
          data-testid="chat-card-confirm"
          :disabled="busy"
          @click="onConfirm"
        >
          {{ confirmLabel }}
        </button>
        <button
          type="button"
          class="btn-secondary"
          data-testid="chat-card-cancel"
          :disabled="busy"
          @click="onCancel"
        >
          Cancel
        </button>
      </div>

      <div
        v-else-if="card.state === 'confirmed'"
        class="chat-card-status chat-card-confirmed"
        data-testid="chat-card-confirmed"
      >
        Confirmed by {{ confirmedByName }}
      </div>

      <div
        v-else-if="card.state === 'cancelled'"
        class="chat-card-status chat-card-cancelled"
        data-testid="chat-card-cancelled"
      >
        Dismissed
      </div>
    </div>
  </TrustZoneFrame>
</template>

<style scoped>
.chat-card-inner {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.chat-card-title {
  font-weight: 600;
  color: var(--ink-primary);
  font-size: var(--text-sm);
}

.chat-card-rows {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.chat-card-row {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.chat-card-warning {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-waiting);
}

.chat-card-error {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.chat-card-actions {
  display: flex;
  gap: var(--space-2);
  margin-top: var(--space-1);
}

.btn-primary,
.btn-secondary {
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  cursor: pointer;
  border: 1px solid var(--line);
}

.btn-primary {
  background: var(--accent);
  color: var(--ink-on-accent);
  border-color: var(--accent);
}

.btn-secondary {
  background: transparent;
  color: var(--ink-primary);
}

.btn-primary:disabled,
.btn-secondary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.chat-card-status {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.chat-card-confirmed {
  color: var(--status-done);
}
</style>
