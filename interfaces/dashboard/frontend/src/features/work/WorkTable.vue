<script setup lang="ts">
import { computed } from 'vue'
import { modeLabel } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { elapsedLabel } from '../../shared/elapsed'
import {
  DASH,
  costLabel,
  graphLabel,
  hasHollowDot,
  isWaiting,
  openLabel,
  outcomeText,
  outcomeTone,
  ownerLabel,
  sourceLabel,
  whereText,
} from './workCopy'

// T1702 (v14 §4.1 "Table columns"; AS-WRK-06; P:1811-1836): the Work table.
// One row per run on the shell ground; the header and every row share one
// track list, so a cell sits under its column. What a row says about a run
// lives in workCopy.ts, shared with the board's card.

type RunCard = components['schemas']['RunCard']

const props = defineProps<{ runs: RunCard[] }>()

const emit = defineEmits<{ open: [run: RunCard] }>()

// P:1813: the track list the header and the rows share.
const TRACKS =
  '86px minmax(0, 1.5fr) 140px minmax(0, 1.1fr) 140px minmax(0, 1.3fr) 132px 84px 80px 104px'

// The header in the spec's order; the last column is the Open button's,
// named for screen readers only where the prototype leaves it blank.
const HEADERS = [
  { col: 'run', label: 'Run' },
  { col: 'item', label: 'Work item' },
  { col: 'graph', label: 'Graph' },
  { col: 'arm', label: 'Arm' },
  { col: 'outcome', label: 'Outcome' },
  { col: 'where', label: 'Where / reason' },
  { col: 'revise', label: 'revise' },
  { col: 'cost', label: 'Cost' },
  { col: 'elapsed', label: 'Elapsed' },
  { col: 'open', label: 'Open' },
] as const

// What one row says. A cell that may be cut with an ellipsis repeats its
// text in `title`, so nothing is lost on hover.
const rows = computed(() =>
  props.runs.map((run) => {
    const mode = modeLabel(run.mode)
    const title = decodeClassB(run.title)
    const meta = `${sourceLabel(run.source)} · ${run.external_reference ?? DASH} · ${ownerLabel(run)}`
    const graph = graphLabel(run)
    const where = whereText(run) || DASH
    return {
      run,
      waiting: isWaiting(run),
      mode: run.rerun_of ? `${mode} · re-run of ${run.rerun_of}` : mode,
      title,
      meta,
      graph,
      where,
      cost: costLabel(run.cost_usd),
      elapsed: elapsedLabel(run.elapsed_s),
      tone: outcomeTone(run),
      hollow: hasHollowDot(run),
      outcome: outcomeText(run),
      open: openLabel(run),
    }
  }),
)
</script>

<template>
  <div class="work-table" role="table" aria-label="Work items" data-testid="work-table">
    <div class="work-table-inner">
      <div
        class="work-table-head"
        role="row"
        :style="{ gridTemplateColumns: TRACKS }"
        data-testid="work-table-head"
      >
        <span
          v-for="h in HEADERS"
          :key="h.col"
          role="columnheader"
          :data-testid="`work-th-${h.col}`"
          ><span v-if="h.col === 'open'" class="vh">{{ h.label }}</span
          ><template v-else>{{ h.label }}</template></span
        >
      </div>

      <div class="work-table-body" role="rowgroup">
        <div
          v-for="row in rows"
          :key="row.run.id"
          class="work-row"
          :class="{ 'is-waiting': row.waiting }"
          role="row"
          :style="{ gridTemplateColumns: TRACKS }"
          :data-testid="`work-row-${row.run.id}`"
        >
          <span role="cell" class="cell-run" :data-testid="`work-cell-${row.run.id}-run`">
            <span
              class="run-id"
              :title="row.run.id"
              :data-testid="`work-cell-${row.run.id}-run-id`"
              >{{ row.run.id }}</span
            >
            <span
              class="run-mode"
              :class="{ 'is-swarm': row.run.mode === 'swarm' }"
              :title="row.mode"
              :data-testid="`work-cell-${row.run.id}-run-mode`"
              >{{ row.mode }}</span
            >
          </span>

          <span role="cell" class="cell-item" :data-testid="`work-cell-${row.run.id}-item`">
            <span
              class="item-title"
              :title="row.title"
              :data-testid="`work-cell-${row.run.id}-item-title`"
              >{{ row.title }}</span
            >
            <span
              class="item-meta"
              :title="row.meta"
              :data-testid="`work-cell-${row.run.id}-item-meta`"
              >{{ row.meta }}</span
            >
          </span>

          <span
            role="cell"
            class="cell-mono"
            :title="row.graph"
            :data-testid="`work-cell-${row.run.id}-graph`"
            >{{ row.graph }}</span
          >

          <!-- the run card carries no arm and no traversals yet (FR-X-018) -->
          <span role="cell" class="cell-mono" :data-testid="`work-cell-${row.run.id}-arm`">{{
            DASH
          }}</span>

          <span
            role="cell"
            class="cell-outcome"
            :class="row.tone"
            :data-testid="`work-cell-${row.run.id}-outcome`"
          >
            <span class="dot" :class="{ 'is-hollow': row.hollow }"></span>
            <span
              class="outcome-text"
              :title="row.outcome"
              :data-testid="`work-cell-${row.run.id}-outcome-text`"
              >{{ row.outcome }}</span
            >
          </span>

          <span
            role="cell"
            class="cell-mono"
            :title="row.where"
            :data-testid="`work-cell-${row.run.id}-where`"
            >{{ row.where }}</span
          >

          <span role="cell" class="cell-mono" :data-testid="`work-cell-${row.run.id}-revise`">{{
            DASH
          }}</span>

          <span role="cell" class="cell-cost" :data-testid="`work-cell-${row.run.id}-cost`">{{
            row.cost
          }}</span>

          <span role="cell" class="cell-mono" :data-testid="`work-cell-${row.run.id}-elapsed`">{{
            row.elapsed
          }}</span>

          <span role="cell" class="cell-open" :data-testid="`work-cell-${row.run.id}-open`">
            <button
              type="button"
              class="open"
              :class="{ 'is-waiting': row.run.needs_me }"
              :data-testid="`work-open-${row.run.id}`"
              @click="emit('open', row.run)"
            >
              {{ row.open }}
            </button>
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* below a 1280px table the wrapper scrolls inside itself, never the page;
   the bar it gets is the base style's (tokens/base.css). It is also the
   containing block for the header's visually hidden text, so that stays
   inside the scroll and does not widen the page. */
.work-table {
  position: relative;
  max-width: 1840px;
  overflow-x: auto;
}

.work-table-inner {
  min-width: 1280px;
}

.work-table-head,
.work-row {
  display: grid;
  gap: var(--space-3);
}

.work-table-head {
  padding: 0 16px 10px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.work-table-body {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.work-row {
  align-items: center;
  padding: 12px 16px;
  border-radius: var(--radius-9);
  background: var(--ground-shell);
  border: 1px solid var(--line);
  font-size: var(--text-md);
  color: var(--ink-primary);
}

.work-row.is-waiting {
  border-color: var(--status-waiting);
}

.cell-run,
.cell-item {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.cell-run {
  gap: 2px;
}

.cell-item {
  gap: 1px;
}

.cell-run > *,
.cell-item > *,
.cell-mono,
.cell-cost {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.run-id {
  font-family: var(--font-mono);
  font-weight: 500;
}

.run-mode {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.run-mode.is-swarm {
  color: var(--status-running);
}

.item-meta {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.cell-mono,
.cell-cost {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  min-width: 0;
}

.cell-mono {
  color: var(--ink-secondary);
}

.cell-cost {
  color: var(--ink-primary);
}

.cell-outcome {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  white-space: nowrap;
}

.outcome-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.dot.is-hollow {
  background: transparent;
  box-shadow: inset 0 0 0 1.5px currentColor;
}

.cell-outcome.is-waiting {
  color: var(--status-waiting);
}

.cell-outcome.is-running {
  color: var(--status-running);
}

.cell-outcome.is-done {
  color: var(--status-done);
}

.cell-outcome.is-failed {
  color: var(--status-failed);
}

/* a queued run stands in the muted ink (P:4420, OUT.queued) */
.cell-outcome.is-queued {
  color: var(--ink-muted);
}

/* the button fills its column, its text centred (P:1830) */
.open {
  width: 100%;
  cursor: pointer;
  padding: 6px 10px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-12-5);
  white-space: nowrap;
}

.open.is-waiting {
  border-color: var(--status-waiting);
  background: var(--status-waiting);
  color: var(--ink-inverse);
}

/* read by a screen reader, drawn nowhere */
.vh {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0 0 0 0);
  clip-path: inset(50%);
  white-space: nowrap;
  border: 0;
}
</style>
