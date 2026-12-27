<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed } from 'vue'
import type { operations } from '../../api/generated/control-plane/schema'
import { OUTCOMES, outcomeSegments, selectedWeeks, type Period } from './metrics.adapter'

type ClosedRuns =
  operations['metrics_getClosedRunsPerWeek']['responses'][200]['content']['application/json']

const props = defineProps<{ data: ClosedRuns | null; failed: boolean; period: Period }>()

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** The wire sends a calendar date, so it is read as text and no time zone applies. */
const weekLabel = (date: string) => `${MONTHS[Number(date.slice(5, 7)) - 1]} ${date.slice(8, 10)}`

const weeks = computed(() => {
  const all = props.data?.weeks ?? []
  const max = Math.max(1, ...all.map((w) => w.total))
  const firstLit = all.length - selectedWeeks(props.period)
  return all.map((w, i) => ({
    start: w.week_start,
    label: weekLabel(w.week_start),
    total: w.total,
    dim: i < firstLit,
    segments: outcomeSegments(w).map((s) => ({
      ...s,
      height: Math.max(2, (s.count / max) * 150),
    })),
  }))
})
const empty = computed(() => weeks.value.every((w) => w.total === 0))
const columns = computed(() =>
  weeks.value.some((w) => w.segments.some((s) => s.outcome === 'other'))
    ? [...OUTCOMES, 'other']
    : [...OUTCOMES],
)
const countOf = (segments: { outcome: string; count: number }[], outcome: string) =>
  segments.find((s) => s.outcome === outcome)?.count ?? 0
</script>

<template>
  <section class="card" data-testid="closed-runs-card">
    <header class="card-head">
      <h2 class="card-title">Closed runs per week</h2>
      <span class="hint">by outcome · selected period at full strength</span>
    </header>
    <StateNote kind="error" v-if="failed" data-testid="closed-runs-error">
      The closed runs could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!data">Loading…</StateNote>
    <StateNote kind="empty" v-else-if="empty" data-testid="closed-runs-empty">
      No closed runs in these weeks.
    </StateNote>
    <template v-else>
      <ul class="legend">
        <li v-for="o in columns" :key="o">
          <span class="swatch" :class="`is-${o}`" aria-hidden="true" />{{ o }}
        </li>
      </ul>
      <div class="plot" aria-hidden="true">
        <div
          v-for="w in weeks"
          :key="w.start"
          class="week"
          :class="{ 'is-dim': w.dim }"
          :title="`${w.label}: ${w.segments.map((s) => `${s.count} ${s.outcome}`).join(', ')}`"
          :data-testid="`week-${w.start}`"
        >
          <span class="total">{{ w.total }}</span>
          <span
            v-for="s in w.segments"
            :key="s.outcome"
            class="seg"
            :class="`is-${s.outcome}`"
            :style="{ height: `${s.height}px` }"
            :data-testid="`seg-${w.start}-${s.outcome}`"
          />
        </div>
      </div>
      <div class="axis" aria-hidden="true">
        <span v-for="w in weeks" :key="w.start">{{ w.label }}</span>
      </div>
      <table class="visually-hidden">
        <caption>
          Closed runs per week by outcome
        </caption>
        <thead>
          <tr>
            <th>Week</th>
            <th v-for="o in columns" :key="o">{{ o }}</th>
            <th>Total</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="w in weeks" :key="w.start">
            <th>{{ w.label }}</th>
            <td v-for="o in columns" :key="o">{{ countOf(w.segments, o) }}</td>
            <td>{{ w.total }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

<style scoped src="./metrics.card.css"></style>
<style scoped>
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.legend li {
  display: flex;
  align-items: center;
  gap: 6px;
}
.swatch {
  width: 9px;
  height: 9px;
  border-radius: 2px;
}
.plot {
  box-sizing: border-box;
  display: flex;
  align-items: flex-end;
  gap: 10px;
  height: 190px;
  margin-top: 14px;
  border-bottom: 1px solid var(--line-strong);
}
.week {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.week.is-dim {
  opacity: 0.45;
}
.total {
  text-align: center;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.seg {
  display: block;
  border-radius: 2px;
}
.is-completed {
  background: var(--status-done);
}
.is-escalated {
  background: var(--status-waiting);
}

.is-failed {
  background: var(--status-failed);
}
.is-rejected {
  background: var(--ink-secondary);
}
.is-other {
  background: var(--status-running);
}
.axis {
  display: flex;
  gap: 10px;
  margin-top: 6px;
}
.axis span {
  flex: 1;
  min-width: 0;
  text-align: center;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
