<script setup lang="ts">
import { computed, ref } from 'vue'
import type { operations } from '../../api/generated/control-plane/schema'
import { returnPerDollar } from './metrics.adapter'

type BySource = operations['metrics_getBySource']['responses'][200]['content']['application/json']

const props = defineProps<{ costPerPr: number | null; bySource: BySource | null }>()

// The person's own assumptions (FR-RD-013); the steppers keep them in range.
const hours = ref(4)
const rate = ref(90)
const step = (value: number, by: number, min: number, max: number) =>
  Math.min(max, Math.max(min, value + by))

const whole = (amount: number) => `$${amount.toLocaleString('en-US')}`
const result = computed(() => returnPerDollar(hours.value, rate.value, props.costPerPr))

const rows = computed(() => {
  const value = hours.value * rate.value
  const sources = props.bySource?.sources
  const merged = sources?.reduce((sum, s) => sum + s.merged, 0)
  const unpriced = sources?.reduce((sum, s) => sum + s.unpriced_runs, 0)
  return [
    { key: 'value', label: 'Value of one merged PR by hand', figure: whole(value) },
    {
      key: 'cost',
      label: 'Cost per merged PR',
      figure: props.costPerPr === null ? 'not measured' : `$${props.costPerPr.toFixed(2)}`,
    },
    { key: 'merged', label: 'Merged PRs in the period', figure: merged ?? 'not measured' },
    {
      key: 'total',
      label: 'Value of those PRs by hand',
      figure: merged === undefined ? 'not measured' : whole(merged * value),
    },
    { key: 'unpriced', label: 'Unpriced runs left out', figure: unpriced ?? 'not measured' },
  ]
})
</script>

<template>
  <section class="card" data-testid="return-on-spend-card">
    <header class="card-head">
      <h2 class="card-title">Return on spend</h2>
      <span class="hint">a model, not a measurement · set your own assumptions</span>
    </header>
    <div class="controls">
      <div class="knob">
        <span class="knob-label">Hours per PR by hand</span>
        <div class="stepper">
          <button
            type="button"
            aria-label="Fewer hours per PR"
            data-testid="ros-hours-dec"
            @click="hours = step(hours, -1, 1, 16)"
          >
            −
          </button>
          <span data-testid="ros-hours">{{ hours }} h</span>
          <button
            type="button"
            aria-label="More hours per PR"
            data-testid="ros-hours-inc"
            @click="hours = step(hours, 1, 1, 16)"
          >
            +
          </button>
        </div>
      </div>
      <div class="knob">
        <span class="knob-label">Loaded hourly rate</span>
        <div class="stepper">
          <button
            type="button"
            aria-label="Lower hourly rate"
            data-testid="ros-rate-dec"
            @click="rate = step(rate, -10, 40, 250)"
          >
            −
          </button>
          <span data-testid="ros-rate">${{ rate }}</span>
          <button
            type="button"
            aria-label="Higher hourly rate"
            data-testid="ros-rate-inc"
            @click="rate = step(rate, 10, 40, 250)"
          >
            +
          </button>
        </div>
      </div>
      <div class="result">
        <span class="knob-label">returned per $1 spent</span>
        <span
          class="figure"
          :class="{ 'is-empty': result === null, 'is-loss': result !== null && result < 1 }"
          data-testid="ros-result"
          >{{ result === null ? 'not measured' : `$${result.toFixed(2)}` }}</span
        >
      </div>
    </div>
    <div class="rows">
      <div v-for="r in rows" :key="r.key" class="row" :data-testid="`ros-row-${r.key}`">
        <span>{{ r.label }}</span>
        <span class="num">{{ r.figure }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped src="./metrics.card.css"></style>
<style scoped>
.controls {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 16px;
  margin-top: 16px;
}
.knob {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.knob-label {
  white-space: nowrap;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.stepper {
  display: flex;
  align-items: center;
  width: 136px;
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
  font: inherit;
  font-size: var(--text-16);
  cursor: pointer;
}
.stepper span {
  flex: 1;
  text-align: center;
  font-size: var(--text-md);
}
.result {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  margin-left: auto;
}
.figure {
  font-family: var(--font-mono);
  font-size: var(--text-30);
  font-weight: 600;
  line-height: 32px;
  color: var(--status-done);
}
.figure.is-loss {
  color: var(--status-failed);
}
.figure.is-empty {
  font-size: var(--text-16);
  color: var(--ink-muted);
}
.rows {
  margin-top: 14px;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 0;
  border-top: 1px solid var(--line);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.num {
  font-family: var(--font-mono);
  color: var(--ink-primary);
}
</style>
