<script setup lang="ts">
import { computed } from 'vue'
import { elapsedLabel } from '../../shared/elapsed'
import {
  capitalise,
  costLabel,
  OUTCOME_LEGEND,
  stateText,
  stateTone,
  type Decision,
  type Run,
} from './runCopy'

// T1801 (v14 §5.1; FR-RUN-001; P:150-172 and P:220-222): the run rail. How
// the run stands, how far it has got, what it has spent and how long it has
// taken; the outcomes the colours stand for; and, while a decision waits for
// the caller, the way to it.

const props = defineProps<{
  run: Run
  graphName: string | null
  decision: Decision | null
}>()

const emit = defineEmits<{ 'open-decision': [id: string] }>()

const pillText = computed(() => capitalise(stateText(props.run.state)))
const pillTone = computed(() => stateTone(props.run.state))

const progressText = computed(
  () => `${props.run.progress.done} of ${props.run.progress.total} nodes`,
)
const progressPct = computed(() => {
  const { done, total } = props.run.progress
  if (total <= 0) return 0
  return Math.min(100, (done / total) * 100)
})

const graphChip = computed(() =>
  props.graphName === null ? '—' : `${props.graphName} · ${props.run.mode}`,
)
const budgetChip = computed(() =>
  props.run.budget_usd === null ? 'no limit' : `$${props.run.budget_usd}`,
)

// ◉ Waiting on you, then the kind of decision, the node and the work item,
// each only when the wire carries it (FR-RUN-001's example).
const waitingText = computed(() => {
  if (!props.decision) return ''
  const parts = ['Waiting on you', props.decision.label]
  const nodes = props.run.where.join(' · ')
  if (nodes) parts.push(nodes)
  if (props.decision.work_item) parts.push(props.decision.work_item)
  return parts.join(' · ')
})
</script>

<template>
  <aside class="run-rail" data-testid="run-rail">
    <div class="rail-top">
      <div class="state-row">
        <span class="pill" :class="pillTone" data-testid="run-rail-state"
          ><span aria-hidden="true" class="dot"></span>{{ pillText }}</span
        >
        <span class="progress-text" data-testid="run-rail-progress">{{ progressText }}</span>
      </div>

      <div aria-hidden="true" class="bar" data-testid="run-rail-bar">
        <div :style="{ width: `${progressPct}%` }"></div>
      </div>

      <div class="tiles" data-testid="run-rail-tiles">
        <div class="tile">
          <div class="tile-label">Spend</div>
          <div class="tile-value" data-testid="run-rail-spend">
            {{ costLabel(props.run.cost_usd) }}
          </div>
        </div>
        <div class="tile">
          <div class="tile-label">Elapsed</div>
          <div class="tile-value" data-testid="run-rail-elapsed">
            {{ elapsedLabel(props.run.elapsed_s) }}
          </div>
        </div>
      </div>

      <div class="chips" data-testid="run-rail-chips">
        <div class="chip">
          <span class="chip-key">graph</span>
          <span
            class="chip-value"
            data-testid="run-rail-graph"
            :title="props.graphName ?? undefined"
            >{{ graphChip }}</span
          >
        </div>
        <div class="chip">
          <span class="chip-key">budget</span>
          <span class="chip-value" data-testid="run-rail-budget">{{ budgetChip }}</span>
        </div>
      </div>
    </div>

    <div class="rail-scroll">
      <div class="legend" data-testid="run-legend">
        <span class="legend-caption">Outcomes</span>
        <span
          v-for="item in OUTCOME_LEGEND"
          :key="item.outcome"
          class="legend-item"
          :class="item.tone"
          :data-testid="`run-legend-${item.outcome}`"
          ><span aria-hidden="true" class="dot"></span>{{ item.outcome }}</span
        >
      </div>
    </div>

    <button
      v-if="props.decision"
      type="button"
      class="waiting"
      data-testid="run-waiting-decision"
      @click="emit('open-decision', props.decision.id)"
    >
      <span aria-hidden="true" class="pulse">◉</span> {{ waitingText }}
    </button>
  </aside>
</template>

<style scoped>
.run-rail {
  display: flex;
  flex-direction: column;
  flex: none;
  width: 264px;
  min-height: 0;
  background: var(--ground-shell);
  border-right: 1px solid var(--line);
  color: var(--ink-primary);
}

/* P:153 */
.rail-top {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 16px 14px;
  border-bottom: 1px solid var(--line);
}

.state-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* P:156 */
.pill {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 12px;
  background: var(--status-idle-tint);
  color: var(--ink-muted);
  font-size: var(--text-sm);
  font-weight: 600;
  white-space: nowrap;
}

.pill.is-running {
  background: var(--status-running-tint);
  color: var(--status-running);
}

.pill.is-waiting {
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
}

.pill.is-done {
  background: var(--status-done-tint);
  color: var(--status-done);
}

.pill.is-idle {
  background: var(--status-idle-tint);
}

.dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.progress-text {
  flex: 1;
  text-align: right;
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-muted);
  white-space: nowrap;
}

/* P:159 */
.bar {
  height: 4px;
  border-radius: 2px;
  background: var(--ground-raised);
  overflow: hidden;
}

.bar > div {
  height: 100%;
  background: var(--status-done);
}

/* P:161 */
.tiles {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.tile {
  padding: 9px 11px;
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  border: 1px solid var(--line);
}

.tile-label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.tile-value {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: var(--text-xl);
  font-weight: 600;
  white-space: nowrap;
}

/* P:165 */
.chips {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.chip {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr);
  gap: 8px;
  font-size: var(--text-sm);
}

.chip-key {
  color: var(--ink-muted);
}

.chip-value {
  font-family: var(--font-mono);
  color: var(--ink-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.rail-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 14px 16px;
}

/* the Outcome legend of the spec: the tones the surfaces paint outcomes in */
.legend {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.legend-caption {
  margin-bottom: 4px;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-primary);
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--text-xs);
}

.legend-item.is-done {
  color: var(--status-done);
}

.legend-item.is-running {
  color: var(--status-running);
}

.legend-item.is-queued {
  color: var(--ink-muted);
}

.legend-item.is-waiting {
  color: var(--status-waiting);
}

.legend-item.is-failed {
  color: var(--status-failed);
}

/* P:221 */
.waiting {
  flex: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin: 0 10px 12px;
  padding: 10px 12px;
  border-radius: var(--radius-9);
  border: 1px solid var(--status-waiting);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
  text-align: left;
}

.waiting::after {
  content: '→';
  margin-left: auto;
}

.pulse {
  animation: run-rail-pulse 1.6s ease-in-out infinite;
}

@keyframes run-rail-pulse {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.35;
  }
}
</style>
