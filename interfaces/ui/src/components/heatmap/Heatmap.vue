<script setup lang="ts">
// 018 T070 (S10, FR-052): Compare's "Rework by canonical_stage" heatmap.
// Presentational — the compare read maps into these display shapes; the
// intensity rides a token scale (a --heat-* step via color-mix), never a
// literal colour.
export interface HeatCell {
  state: 'value' | 'low_n' | 'blank'
  value: number | null
  n: number
}

defineProps<{
  columns: string[]
  rows: { name: string; cells: HeatCell[] }[]
}>()

/** The heat step for a value: 0..1 clamped onto five token steps. */
function stepOf(cell: HeatCell): number {
  if (cell.state === 'blank' || cell.value === null) return 0
  const v = Math.max(0, Math.min(1, cell.value))
  return Math.min(5, 1 + Math.floor(v * 5))
}

function titleOf(column: string, cell: HeatCell): string {
  if (cell.state === 'blank') return `${column} · not measured`
  return `${column} · ${cell.state === 'low_n' ? 'low n · ' : ''}n=${cell.n}`
}
</script>

<template>
  <div class="cmp-heatmap" data-testid="heatmap">
    <div class="grid" :style="{ '--cols': columns.length }">
      <span />
      <span v-for="c in columns" :key="c" class="col" :title="c" data-testid="heat-column">{{
        c
      }}</span>
      <div v-for="row in rows" :key="row.name" class="row" data-testid="heat-row">
        <span class="row-name">{{ row.name }}</span>
        <span
          v-for="(cell, i) in row.cells"
          :key="i"
          class="cell"
          :class="[
            `heat-scale-${cell.state === 'blank' ? 0 : stepOf(cell)}`,
            { 'low-n': cell.state === 'low_n' },
          ]"
          data-testid="heat-cell"
          :title="titleOf(columns[i], cell)"
          >{{ cell.state === 'value' && cell.value !== null ? cell.value.toFixed(2) : '' }}</span
        >
      </div>
    </div>
  </div>
</template>

<style scoped>
.cmp-heatmap {
  overflow-x: auto;
}
.grid {
  display: grid;
  grid-template-columns: 330px repeat(var(--cols), minmax(0, 1fr));
  gap: 3px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}
.col {
  height: 84px;
  box-sizing: border-box;
  display: flex;
  /* Vertical and turned half round: the start of the line is at the foot, by the cells.
     No padding: the longest stage name takes the whole height. */
  justify-content: flex-start;
  align-items: center;
  justify-self: center;
  color: var(--ink-muted);
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  white-space: nowrap;
}
.row {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
}
.row-name {
  align-self: center;
  padding-right: 10px;
  color: var(--ink-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cell {
  height: 32px;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-sm);
  color: var(--ink-secondary);
  border: 1px solid var(--line);
}
/* The token scale: five steps over the failure token, muted for low n. */
.cell.heat-scale-1 {
  background: color-mix(in srgb, var(--status-failed) 12%, transparent);
}
.cell.heat-scale-2 {
  background: color-mix(in srgb, var(--status-failed) 26%, transparent);
}
.cell.heat-scale-3 {
  background: color-mix(in srgb, var(--status-failed) 42%, transparent);
}
.cell.heat-scale-4 {
  background: color-mix(in srgb, var(--status-failed) 60%, transparent);
  color: var(--ink-primary);
}
.cell.heat-scale-5 {
  background: color-mix(in srgb, var(--status-failed) 80%, transparent);
  color: var(--ink-primary);
}
.cell.low-n {
  color: var(--ink-muted);
}
.cell.heat-scale-0 {
  background: transparent;
  border-style: dashed;
}
</style>
