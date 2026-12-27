<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed } from 'vue'
import type { operations } from '../../api/generated/control-plane/schema'
import { sourceRow } from './metrics.adapter'

type BySource = operations['metrics_getBySource']['responses'][200]['content']['application/json']

const props = defineProps<{ data: BySource | null; failed: boolean }>()

const rows = computed(() =>
  (props.data?.sources ?? []).map((s) => ({
    source: s.source,
    merged: s.merged,
    ...sourceRow(s),
  })),
)
const unpriced = computed(() =>
  (props.data?.sources ?? []).reduce((sum, s) => sum + s.unpriced_runs, 0),
)
</script>

<template>
  <section class="card" data-testid="by-source-card">
    <header class="card-head">
      <h2 class="card-title">By source</h2>
      <span class="hint">what the factory finishes, per trigger</span>
    </header>
    <StateNote kind="error" v-if="failed" data-testid="by-source-error">
      The sources could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!data">Loading…</StateNote>
    <StateNote kind="empty" v-else-if="!rows.length" data-testid="by-source-empty">
      No runs in this period.
    </StateNote>
    <template v-else>
      <div class="grid head">
        <span>Source</span><span class="right">Items</span><span>Merged</span><span>Unattended</span
        ><span class="right">$ / PR</span>
      </div>
      <div v-for="r in rows" :key="r.source" class="grid row" :data-testid="`source-${r.source}`">
        <span>{{ r.source }}</span>
        <span class="right num">{{ r.items }}</span>
        <span class="share">
          <span class="num">{{ r.merged }} · {{ r.mergedPct }}%</span>
          <span class="track" aria-hidden="true">
            <span class="bar" :style="{ width: `${r.mergedPct}%` }" />
          </span>
        </span>
        <span class="muted">not recorded</span>
        <span class="right num">{{ r.perPr }}</span>
      </div>
      <p v-if="unpriced" class="hint note">
        {{ unpriced }} unpriced {{ unpriced === 1 ? 'run is' : 'runs are' }} left out of the cost.
      </p>
    </template>
  </section>
</template>

<style scoped src="./metrics.card.css"></style>
<style scoped>
.grid {
  display: grid;
  grid-template-columns: 110px 60px minmax(0, 1fr) minmax(0, 1fr) 84px;
  gap: 12px;
  align-items: center;
}
.head {
  margin-top: 14px;
  padding-bottom: 8px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.row {
  padding: 9px 0;
  border-top: 1px solid var(--line);
  font-size: var(--text-md);
}
.right {
  text-align: right;
}
.num {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}
.muted {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.share {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  white-space: nowrap;
}
.track {
  height: 4px;
  overflow: hidden;
  border-radius: 2px;
  background: var(--ground-raised);
}
.bar {
  display: block;
  height: 100%;
  background: var(--status-done);
}
.note {
  margin-top: 8px;
}
</style>
