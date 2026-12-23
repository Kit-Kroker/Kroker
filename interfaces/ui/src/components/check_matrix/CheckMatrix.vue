<script setup lang="ts">
// 018 T077 (S12, FR-050/FR-051): the Interfaces matrix. Presentational —
// the reads map into these display shapes. Each cell shows its state as a
// mark; the planned row dims; a row with a 'no' cell and each fact stand out.
export type CellState = 'yes' | 'no' | 'partial' | 'not_measured' | 'planned'

export interface MatrixCell {
  state: CellState
  text: string
}

withDefaults(
  defineProps<{
    columns: { key: string; name: string; ref: string }[]
    rows: { harness: string; sub: string; planned: boolean; cells: MatrixCell[] }[]
    facts: { who: string; severity: 'warn' | 'error'; text: string }[]
    /** The header of the first column. */
    lead?: string
  }>(),
  { lead: 'harness' },
)

const MARKS: Record<CellState, string> = {
  yes: '✓',
  no: '✕',
  partial: '!',
  not_measured: '·',
  planned: '·',
}
</script>

<template>
  <div class="cmp-check-matrix" data-testid="check-matrix">
    <div class="matrix" role="table" :style="{ '--cols': columns.length }">
      <div class="grid head" role="row">
        <span class="lead" role="columnheader">{{ lead }}</span>
        <span
          v-for="c in columns"
          :key="c.key"
          class="col"
          role="columnheader"
          data-testid="matrix-column"
        >
          <span class="name">{{ c.name }}</span>
          <span class="ref">{{ c.ref }}</span>
        </span>
      </div>
      <div class="rows" role="rowgroup">
        <div
          v-for="row in rows"
          :key="row.harness"
          class="grid row"
          role="row"
          data-testid="matrix-row"
          :class="{ planned: row.planned, refused: row.cells.some((c) => c.state === 'no') }"
        >
          <span class="who-cell" role="rowheader">
            <span class="harness">{{ row.harness }}</span>
            <span v-if="row.sub" class="sub">{{ row.sub }}</span>
          </span>
          <span
            v-for="(cell, i) in row.cells"
            :key="i"
            class="cell"
            role="cell"
            data-testid="matrix-cell"
            :data-state="cell.state"
            :class="`mark-${cell.state}`"
          >
            <span class="glyph" aria-hidden="true">{{ MARKS[cell.state] }}</span>
            <span v-if="cell.text" class="text">{{ cell.text }}</span>
          </span>
        </div>
      </div>
    </div>
    <ul v-if="facts.length" class="facts">
      <li
        v-for="f in facts"
        :key="`${f.who}-${f.text}`"
        data-testid="matrix-fact"
        :data-severity="f.severity"
        :class="`sev-${f.severity}`"
      >
        <span class="glyph" aria-hidden="true">{{ f.severity === 'error' ? '✕' : '!' }}</span>
        <span class="body">
          <span class="who">{{ f.who }}</span>
          <span class="text">{{ f.text }}</span>
        </span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.cmp-check-matrix {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.grid {
  display: grid;
  grid-template-columns: 190px repeat(var(--cols), minmax(0, 1fr));
  gap: 10px;
  border: 1px solid transparent;
}
.head {
  padding: 0 16px var(--space-2);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.col {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.col .name {
  color: var(--ink-secondary);
}
.col .ref {
  font: 10.5px/1.3 var(--font-mono);
  overflow-wrap: anywhere;
}
.rows {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.row {
  align-items: center;
  padding: 12px 16px;
  border-color: var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
}
.row.refused {
  border-color: var(--status-failed);
}
.row.planned {
  border-color: var(--line);
  opacity: 0.7;
}
.who-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.harness {
  font: 500 var(--text-md) / 1.4 var(--font-mono);
  color: var(--ink-primary);
}
.sub {
  font-size: 11.5px;
  color: var(--ink-muted);
}
.cell {
  display: flex;
  align-items: baseline;
  gap: 6px;
  min-width: 0;
  font-size: 12.5px;
}
.cell .text {
  font: 11.5px/1.5 var(--font-mono);
  color: var(--ink-secondary);
}
/* Marks over the status tokens — no literals (TOKENS-2). */
.mark-yes .glyph {
  color: var(--status-done);
}
.mark-no .glyph {
  color: var(--status-failed);
}
.mark-partial .glyph {
  color: var(--status-waiting);
}
.mark-not_measured .glyph,
.mark-planned .glyph {
  color: var(--ink-muted);
}
.facts {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.facts li {
  display: flex;
  gap: 10px;
  max-width: 1000px;
  padding: 12px 14px;
  border: 1px solid;
  border-radius: var(--radius-9);
}
.facts li.sev-warn {
  border-color: var(--status-waiting);
  background: var(--status-waiting-tint);
}
.sev-warn .glyph {
  color: var(--status-waiting);
}
.facts li.sev-error {
  border-color: var(--status-failed);
  background: var(--status-failed-tint);
}
.sev-error .glyph {
  color: var(--status-failed);
}
.body {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.facts .who {
  font: 500 12.5px/1.4 var(--font-mono);
  color: var(--ink-primary);
}
.facts .text {
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}
</style>
