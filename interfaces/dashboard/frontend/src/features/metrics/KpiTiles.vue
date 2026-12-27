<script setup lang="ts">
import type { operations } from '../../api/generated/control-plane/schema'
import {
  deltaLabel,
  deltaTone,
  kpiValue,
  sparkPoints,
  type KpiKey,
  type Period,
} from './metrics.adapter'

type Kpis = operations['metrics_getKpis']['responses'][200]['content']['application/json']

defineProps<{ kpis: Kpis; period: Period }>()

const TILES: { key: KpiKey; name: string; def: string }[] = [
  {
    key: 'finished_without_person',
    name: 'Finished without a person',
    def: 'Merged runs that opened no decision.',
  },
  {
    key: 'cost_per_merged_pr',
    name: 'Cost per merged PR',
    def: 'Failed runs included; unpriced runs are left out and counted under By source.',
  },
  {
    key: 'merged_prs_per_week',
    name: 'Merged PRs per week',
    def: 'Runs that ended completed at deploy.',
  },
  {
    key: 'median_wait_on_you',
    name: 'Median wait on you',
    def: 'The median of decided minus opened, over decisions.',
  },
]

function lastPoint(values: number[]): string[] {
  const points = sparkPoints(values).split(' ')
  return points[points.length - 1].split(',')
}
</script>

<template>
  <div class="kpi-grid" data-testid="metrics-kpi-grid">
    <article v-for="t in TILES" :key="t.key" class="tile" :data-testid="`kpi-${t.key}`">
      <span class="name">{{ t.name }}</span>
      <div class="figure">
        <span
          class="value"
          :class="{ 'is-empty': kpis[t.key].value === null }"
          data-testid="kpi-value"
          >{{ kpiValue(kpis[t.key]) }}</span
        >
        <svg
          v-if="kpis[t.key].sparkline.length >= 2"
          class="spark"
          width="120"
          height="34"
          viewBox="0 0 120 34"
          aria-hidden="true"
          data-testid="kpi-spark"
        >
          <polyline :points="sparkPoints(kpis[t.key].sparkline)" />
          <circle
            :cx="lastPoint(kpis[t.key].sparkline)[0]"
            :cy="lastPoint(kpis[t.key].sparkline)[1]"
            r="3"
          />
        </svg>
      </div>
      <span
        class="delta"
        :data-tone="deltaTone(t.key, kpis[t.key].delta)"
        data-testid="kpi-delta"
        >{{ deltaLabel(kpis[t.key], period) }}</span
      >
      <span class="def" data-testid="kpi-def">{{ t.def }}</span>
    </article>
  </div>
</template>

<style scoped>
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-3);
}
.tile {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--ground-shell);
}
.name {
  font-size: var(--text-md);
  color: var(--ink-secondary);
}
.figure {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  min-height: 34px;
}
.value {
  font-family: var(--font-mono);
  font-size: var(--text-30);
  font-weight: 600;
  line-height: 1.1;
}
.value.is-empty {
  font-size: var(--text-16);
  color: var(--ink-muted);
}
.spark {
  flex: none;
  overflow: visible;
}
.spark polyline {
  fill: none;
  stroke: var(--ink-secondary);
  stroke-width: 1.5;
  stroke-linejoin: round;
  stroke-linecap: round;
}
.spark circle {
  fill: var(--ink-primary);
}
.delta {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.delta[data-tone='good'] {
  color: var(--status-done);
}
.delta[data-tone='bad'] {
  color: var(--status-failed);
}
.def {
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px solid var(--line);
  font-size: var(--text-xs);
  line-height: 1.45;
  color: var(--ink-muted);
}
</style>
