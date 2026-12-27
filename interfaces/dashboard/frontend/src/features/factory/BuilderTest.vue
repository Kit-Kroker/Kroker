<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
// Replays the draft on recent runs, read-only (v14 §10.5).
import type { components } from '../../api/generated/control-plane/schema'

defineProps<{
  name: string
  saved: boolean
  busy: boolean
  runs: components['schemas']['AgentDryRunResult']['runs'] | null
}>()
const emit = defineEmits<{ run: [] }>()

const VERDICTS: Record<string, string> = { same: 'Same', better: 'Better', worse: 'Worse' }
</script>

<template>
  <div class="test">
    <p class="note">
      Run the draft on recent runs of this project. Nothing is written and nobody is asked.
    </p>
    <button
      type="button"
      class="run"
      data-testid="builder-test-run"
      :disabled="busy"
      @click="emit('run')"
    >
      {{ saved ? 'Try on the last 5 runs' : `Save agents/${name}/ and try on the last 5 runs` }}
    </button>
    <StateNote kind="empty" v-if="runs && !runs.length"
      >There are no recent runs to replay.</StateNote
    >
    <ul v-else-if="runs" class="rows">
      <li v-for="row in runs" :key="row.run" class="row" data-testid="builder-test-row">
        <div class="head">
          <span class="id">{{ row.run }}</span>
          <span :class="`is-${row.verdict}`">{{ VERDICTS[row.verdict] ?? row.verdict }}</span>
        </div>
        <div class="detail">{{ row.detail }}</div>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.test {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--space-3);
}
.note {
  margin: 0;
  color: var(--ink-muted);
  font-size: var(--text-sm);
}
.run {
  padding: 8px 14px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}
.rows {
  width: 100%;
  margin: 0;
  padding: 0;
  list-style: none;
}
.row {
  padding: 9px 0;
  border-bottom: 1px solid var(--line);
}
.head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-sm);
}
.id {
  font-family: var(--font-mono);
  color: var(--ink-muted);
}
.is-better {
  color: var(--status-done);
}
.is-worse {
  color: var(--status-failed);
}
.detail {
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}
</style>
