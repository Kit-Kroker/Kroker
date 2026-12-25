<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed } from 'vue'
import type { operations } from '../../api/generated/control-plane/schema'
import { elapsedLabel } from '../../shared/elapsed'
import { longestWait, stageRows } from './metrics.adapter'

type RunTime = operations['metrics_getRunTime']['responses'][200]['content']['application/json']
type DecisionWaits =
  operations['metrics_getDecisionWaits']['responses'][200]['content']['application/json']

const props = defineProps<{
  data: RunTime | null
  failed: boolean
  waits: DecisionWaits | null
  waitsFailed: boolean
}>()

const rows = computed(() => stageRows(props.data?.stages ?? []))

const callout = computed(() => {
  if (props.waitsFailed) return 'The decision waits could not be loaded.'
  const waits = props.waits
  if (!waits) return null
  const longest = longestWait(waits.by_role)
  if (!longest || waits.median_s === null || waits.p90_s === null) {
    return 'No decision was waited on in this period.'
  }
  return (
    `Longest wait on you: ${longest.role}, median ${elapsedLabel(longest.median_s)} ` +
    `(${longest.decisions} decisions). Across ${waits.decisions} decisions the median is ` +
    `${elapsedLabel(waits.median_s)}, p90 ${elapsedLabel(waits.p90_s)}.`
  )
})
</script>

<template>
  <section class="card" data-testid="run-time-card">
    <header class="card-head">
      <h2 class="card-title">Where run time goes</h2>
      <span v-if="data && data.median_run_s !== null" class="hint">
        share of elapsed time · median run {{ elapsedLabel(data.median_run_s) }}
      </span>
    </header>
    <StateNote kind="error" v-if="failed" data-testid="run-time-error">
      The run time could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!data">Loading…</StateNote>
    <StateNote kind="empty" v-else-if="data.runs === 0" data-testid="run-time-empty">
      No completed runs in this period.
    </StateNote>
    <template v-else>
      <div class="rows">
        <div v-for="r in rows" :key="r.stage" class="row" :data-testid="`time-${r.stage}`">
          <span class="label">{{ r.label }}</span>
          <span class="track" aria-hidden="true">
            <span class="bar" :style="{ width: `${r.share * 100}%` }" />
          </span>
          <span class="figure"
            >{{ Math.round(r.share * 100) }}% · {{ elapsedLabel(r.elapsed_s) }}</span
          >
        </div>
      </div>
      <p class="hint note">Waiting on you and queued time are not recorded per stage.</p>
    </template>
    <p v-if="callout" class="callout" data-testid="run-time-callout">{{ callout }}</p>
  </section>
</template>

<style scoped src="./metrics.card.css"></style>
<style scoped>
.rows {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 16px;
}
.row {
  display: grid;
  grid-template-columns: 128px minmax(0, 1fr) 96px;
  gap: 12px;
  align-items: center;
  height: 22px;
}
.label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-md);
}
.track {
  height: 100%;
}
.bar {
  display: block;
  height: 100%;
  border-radius: 3px;
  background: var(--status-running);
}
.figure {
  text-align: right;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.note {
  margin-top: 12px;
}
.callout {
  margin: 16px 0 0;
  padding: 10px 12px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-9);
  background: var(--status-waiting-tint);
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}
</style>
