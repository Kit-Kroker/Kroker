<script setup lang="ts">
// v14 §5.3 (T1805): the selected edge (P:604-627).
import { computed } from 'vue'
import { MAX_TRAVERSALS } from './graphEdits'

const props = defineProps<{ from: string; to: string; max: number | null; backward: boolean }>()
const emit = defineEmits<{ 'set-max': [max: number | null]; remove: [] }>()

// Only a back edge may gain a bound; one that already carries it can be changed.
const locked = computed(() => !props.backward && props.max === null)
</script>

<template>
  <div class="edge-editor" data-testid="design-edge-editor">
    <div>
      <div class="kicker">Edge</div>
      <div class="ends">{{ from }} → {{ to }}</div>
    </div>
    <div class="max">
      <div class="max-head">
        <span class="max-name">max_traversals</span>
        <span class="max-note">
          {{
            backward
              ? 'this edge closes a cycle; the router counts each traversal'
              : 'only a back edge may carry it'
          }}
        </span>
      </div>
      <div class="stepper">
        <button
          type="button"
          data-testid="edge-max-dec"
          aria-label="Fewer traversals"
          :disabled="max === null"
          @click="emit('set-max', max === null || max <= 1 ? null : max - 1)"
        >
          −
        </button>
        <span class="value" data-testid="edge-max-value">{{ max ?? '—' }}</span>
        <button
          type="button"
          data-testid="edge-max-inc"
          aria-label="More traversals"
          :disabled="locked || (max ?? 0) >= MAX_TRAVERSALS"
          @click="emit('set-max', (max ?? 0) + 1)"
        >
          +
        </button>
      </div>
    </div>
    <button type="button" class="delete" data-testid="edge-delete" @click="emit('remove')">
      Delete edge
    </button>
  </div>
</template>

<style scoped>
.edge-editor {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.kicker {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.ends {
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: var(--text-lg);
  font-weight: 600;
  overflow-wrap: anywhere;
}
.max {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.max-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--space-2);
}
.max-name {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  font-weight: 500;
}
.max-note {
  font-size: var(--text-11-5);
  color: var(--ink-muted);
}
.stepper {
  display: flex;
  align-items: center;
  width: 150px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
}
.stepper button {
  width: 36px;
  height: 30px;
  border: none;
  background: none;
  color: var(--ink-secondary);
  font-size: 16px;
  cursor: pointer;
}
.stepper button:disabled {
  cursor: default;
  opacity: 0.4;
}
.value {
  flex: 1;
  text-align: center;
  font-family: var(--font-mono);
  font-size: var(--text-md);
}
.delete {
  align-self: flex-start;
  padding: 7px 13px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
  background: none;
  color: var(--status-failed);
  font-size: var(--text-12-5);
  font-weight: 500;
  cursor: pointer;
}
</style>
