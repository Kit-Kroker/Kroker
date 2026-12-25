<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { PageHeader } from '@kroker/ui'
import { computed, onMounted, ref } from 'vue'
import Heatmap from '@kroker/ui/components/heatmap/Heatmap.vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { CANONICAL_STAGES, armRows, heatRows } from './compare.adapter'

type CompareViewData = components['schemas']['CompareView']

const compare = ref<CompareViewData | null>(null)
const failed = ref(false)

const arms = computed(() => (compare.value ? armRows(compare.value) : []))
const heat = computed(() => (compare.value ? heatRows(compare.value) : []))

onMounted(async () => {
  try {
    const { data, error } = await controlPlane.GET('/compare')
    if (error || !data) {
      failed.value = true
      return
    }
    compare.value = data
  } catch {
    failed.value = true
  }
})
</script>

<template>
  <main class="view" data-testid="compare-view">
    <PageHeader title="Compare" />
    <StateNote kind="error" v-if="failed" data-testid="cmp-error">
      compare read failed — retry in a moment
    </StateNote>
    <StateNote kind="loading" v-else-if="!compare" data-testid="cmp-loading">loading…</StateNote>
    <template v-else>
      <p class="lede" data-testid="cmp-desc">
        The benchmark varies the arm and the graph on the same cases. SC composite =
        {{ compare.weights.quality }} quality + {{ compare.weights.cost }} cost +
        {{ compare.weights.speed }} speed (benchmarks/config.yaml).
      </p>
      <StateNote kind="empty" v-if="arms.length === 0" data-testid="cmp-empty">
        No arms measured yet.
      </StateNote>
      <div class="content">
        <div v-if="arms.length > 0" data-testid="cmp-arms-table">
          <div class="arm-grid arm-head">
            <span>Arm</span>
            <span class="mono">SC</span>
            <span class="mono">$/case</span>
          </div>
          <div class="arm-list">
            <div
              v-for="arm in arms"
              :key="arm.key"
              class="arm-grid arm-row"
              data-testid="cmp-row"
              :data-key="arm.key"
              :data-best="arm.best"
            >
              <span class="arm">
                <span class="arm-name">{{ arm.graph }}</span>
                <span class="arm-note">{{ arm.version }}</span>
              </span>
              <span v-if="arm.sc !== null" class="value" data-testid="cmp-sc">
                {{ arm.sc.toFixed(2) }}
                <span class="bar"><span class="fill" :style="{ width: `${arm.pct}%` }" /></span>
              </span>
              <span v-else class="value none" data-testid="cmp-sc">not measured</span>
              <span class="value none" data-testid="cmp-cost">not measured</span>
            </div>
          </div>
        </div>

        <div class="section-head">
          <h2>Rework by canonical_stage</h2>
          <span class="source">benchmarks/heatmap.py · E-36 · attribution E-77</span>
        </div>
        <p class="section-note">
          Share of cases with FAIL, ESCALATED or REVISED on that stage. A revise round counts as
          rework.
        </p>
        <template v-if="arms.length > 0">
          <p class="section-note muted" data-testid="cmp-heat-note">
            Per-stage shares are not in the compare read yet. The rework edges it records are listed
            below.
          </p>
          <div data-testid="cmp-heat">
            <Heatmap :columns="CANONICAL_STAGES" :rows="heat" />
          </div>
        </template>
        <ul v-if="compare.rework_heatmap.length > 0" class="edges">
          <li
            v-for="edge in compare.rework_heatmap"
            :key="`${edge.from}:${edge.to}`"
            data-testid="cmp-edge"
          >
            <span class="pair">{{ edge.from }} → {{ edge.to }}</span>
            <span class="count">{{ edge.reworks }} rework{{ edge.reworks === 1 ? '' : 's' }}</span>
          </li>
        </ul>
        <StateNote kind="empty" v-else data-testid="cmp-heat-empty"
          >No rework edges recorded.</StateNote
        >
      </div>
    </template>
  </main>
</template>

<style scoped>
.view {
  height: 100%;
  box-sizing: border-box;
  overflow: auto;
  padding: 28px 36px 40px;
}
.lede {
  max-width: 980px;
  margin: 6px 0 22px;
  font-size: 13.5px;
  line-height: 1.5;
  color: var(--ink-secondary);
}
.muted {
  font-size: var(--text-md);
  color: var(--ink-muted);
}
.content {
  max-width: 1400px;
}
.arm-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) repeat(2, minmax(0, 1fr));
  gap: var(--space-3);
  border: 1px solid transparent;
}
.arm-head {
  padding: 0 16px var(--space-2);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.mono {
  font-family: var(--font-mono);
}
.arm-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.arm-row {
  align-items: center;
  padding: 12px 16px;
  border-color: var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
}
.arm-row[data-best='true'] {
  border-color: var(--line-strong);
}
.arm {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.arm-name {
  font: 500 var(--text-md) / 1.4 var(--font-mono);
  color: var(--ink-primary);
}
.arm-note {
  font-size: 11.5px;
  color: var(--ink-muted);
}
.value {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font: 600 14px/1.3 var(--font-mono);
  color: var(--ink-primary);
}
.value.none {
  font-weight: 400;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.bar {
  height: 4px;
  border-radius: 2px;
  background: var(--ground-raised);
  overflow: hidden;
}
.fill {
  display: block;
  height: 100%;
  background: var(--status-running);
}
.section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}
h2 {
  margin: 34px 0 4px;
  font-size: 16px;
  font-weight: 600;
  color: var(--ink-primary);
}
.source {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.section-note {
  margin: 0 0 14px;
  font-size: var(--text-md);
  color: var(--ink-secondary);
}
.section-note.muted {
  color: var(--ink-muted);
}
.edges {
  list-style: none;
  margin: 18px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  max-width: 480px;
}
.edges li {
  display: flex;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
  font: var(--text-sm) / 1.4 var(--font-mono);
  color: var(--ink-primary);
}
.count {
  color: var(--ink-secondary);
}
</style>
