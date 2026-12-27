<script setup lang="ts">
import { ModeChip } from '@kroker/ui'
import { SegmentedControl } from '@kroker/ui'
import type { SegmentOption } from '@kroker/ui'
import { decodeClassB } from '../../shared/classB'
import { stateText, stateTone, type Run } from './runCopy'

// T1801 (v14 §5.1; FR-RUN-001; P:98-147): the run page's bar. The way back,
// the run and how it stands; at the right the tabs, the Observe · Design
// switch, the way into the chat, and the way out for a run in flight.

// The tab as a model: bound by the view, and on its own when nothing binds it.
const tab = defineModel<'graph' | 'board'>('tab', { required: true })

const props = defineProps<{
  run: Run
  hasGraph: boolean
  canCancel: boolean
  cancelling: boolean
  /** The chat's shortcut as the platform writes it. */
  shortcut: string
}>()

const emit = defineEmits<{
  back: []
  design: []
  chat: []
  cancel: []
}>()

const TABS: SegmentOption[] = [
  { value: 'graph', label: 'Graph' },
  { value: 'board', label: 'Board' },
]

const MODE: SegmentOption[] = [
  { value: 'observe', label: 'Observe' },
  { value: 'design', label: 'Design' },
]

function onTab(value: string): void {
  if (value === 'graph' || value === 'board') tab.value = value
}
</script>

<template>
  <header class="run-header" data-testid="run-header">
    <div class="bar-ident">
      <button type="button" class="back" data-testid="run-back" @click="emit('back')">Work</button>
      <span aria-hidden="true" class="sep">/</span>
      <span class="run-id" data-testid="run-id">{{ props.run.id }}</span>
      <span class="run-title" data-testid="run-title">{{ decodeClassB(props.run.title) }}</span>
      <ModeChip :mode="props.run.mode" data-testid="run-mode-chip" />
      <span class="run-state" :class="stateTone(props.run.state)" data-testid="run-state">{{
        stateText(props.run.state)
      }}</span>
    </div>

    <span class="grow"></span>

    <div class="run-actions">
      <SegmentedControl
        :options="TABS"
        :model-value="tab"
        label="Run tabs"
        @update:model-value="onTab"
      />
      <SegmentedControl
        v-if="props.hasGraph && tab === 'graph'"
        :options="MODE"
        model-value="observe"
        label="Mode"
        @update:model-value="emit('design')"
      />
      <button type="button" class="chat" data-testid="run-chat" @click="emit('chat')">
        Chat<span class="chat-key" data-testid="run-chat-key">{{ props.shortcut }}</span>
      </button>
      <button
        v-if="props.canCancel"
        type="button"
        class="cancel"
        data-testid="run-cancel-btn"
        :disabled="props.cancelling"
        @click="emit('cancel')"
      >
        Cancel run
      </button>
    </div>
  </header>
</template>

<style scoped>
/* P:97 */
.run-header {
  flex: none;
  position: relative;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: var(--space-5);
  height: 52px;
  padding: 0 20px;
  background: var(--ground-shell);
  border-bottom: 1px solid var(--line);
  color: var(--ink-primary);
}

.bar-ident {
  display: flex;
  align-items: center;
  flex: 1 1 auto;
  gap: 10px;
  min-width: 0;
}

.back {
  cursor: pointer;
  flex: none;
  white-space: nowrap;
  padding: 0;
  border: none;
  background: none;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: 14px;
}

.sep {
  color: var(--ink-muted);
}

.run-id {
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}

.run-title {
  min-width: 0;
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* P:104 */
.run-state {
  font-size: var(--text-md);
  white-space: nowrap;
}

.run-state.is-running {
  color: var(--status-running);
}

.run-state.is-waiting {
  color: var(--status-waiting);
}

.run-state.is-done {
  color: var(--status-done);
}

.run-state.is-idle {
  color: var(--ink-muted);
}

.grow {
  flex: 1;
  min-width: 0;
}

.run-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* P:131 */
.chat {
  cursor: pointer;
  display: flex;
  align-items: center;
  flex: none;
  gap: 8px;
  white-space: nowrap;
  height: 32px;
  padding: 0 12px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
}

.chat-key {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.cancel {
  cursor: pointer;
  flex: none;
  white-space: nowrap;
  height: 32px;
  padding: 0 12px;
  border-radius: var(--radius-7);
  border: 1px solid var(--status-failed);
  background: transparent;
  color: var(--status-failed);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
}

.cancel:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>
