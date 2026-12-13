<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'

type CompareViewData = components['schemas']['CompareView']

const compare = ref<CompareViewData | null>(null)
const failed = ref(false)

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

function compositeFor(version: string): string {
  const val = compare.value?.composite?.[version]
  return typeof val === 'number' ? val.toFixed(2) : '—'
}
</script>

<template>
  <section class="cmp page" data-testid="compare-view">
    <header class="head">
      <h1>Compare</h1>
      <p v-if="compare" data-testid="cmp-desc" class="desc">
        SC weights: quality {{ compare.weights.quality }} · cost {{ compare.weights.cost }} · speed
        {{ compare.weights.speed }}
      </p>
    </header>

    <div v-if="failed" class="empty" data-testid="cmp-error">
      compare read failed — retry in a moment
    </div>

    <div v-else-if="!compare" class="empty" data-testid="cmp-loading">loading…</div>

    <template v-else>
      <table class="arms" data-testid="cmp-arms-table">
        <thead>
          <tr>
            <th>Graph</th>
            <th>Version</th>
            <th>SC composite</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="arm in compare.arms"
            :key="`${arm.graph}:${arm.version}`"
            data-testid="cmp-row"
          >
            <td class="arm">{{ arm.graph }}</td>
            <td class="version">{{ arm.version }}</td>
            <td class="sc">{{ compositeFor(arm.version) }}</td>
          </tr>
        </tbody>
      </table>

      <h2 class="sub">Rework heatmap</h2>
      <table v-if="compare.rework_heatmap.length > 0" class="arms" data-testid="cmp-heat">
        <thead>
          <tr>
            <th>From</th>
            <th>To</th>
            <th>Reworks</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in compare.rework_heatmap"
            :key="`${row.from}:${row.to}`"
            data-testid="cmp-heat-row"
          >
            <td>{{ row.from }}</td>
            <td>{{ row.to }}</td>
            <td>{{ row.reworks }}</td>
          </tr>
        </tbody>
      </table>
      <div v-else class="empty" data-testid="cmp-heat-empty">No rework edges recorded.</div>
    </template>
  </section>
</template>

<style scoped>
.cmp {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 20px;
}
.head h1 {
  font-family: var(--font-sans);
  font-size: 16px;
  font-weight: 600;
  color: var(--ink-primary);
  margin: 0;
}
.desc {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--ink-muted);
  margin: 4px 0 0;
}
.empty {
  color: var(--ink-muted);
  font-size: 13px;
}
.arms {
  width: 100%;
  max-width: 720px;
  border-collapse: collapse;
  font-family: var(--font-mono);
  font-size: 12px;
}
.arms th {
  text-align: left;
  color: var(--ink-muted);
  font-weight: 500;
  font-size: 11px;
  letter-spacing: 0.04em;
  padding: 6px 10px;
  border-bottom: 1px solid var(--line);
}
.arms td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--line);
  color: var(--ink-primary);
}
.version {
  color: var(--ink-secondary);
}
.sub {
  font-family: var(--font-sans);
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-secondary);
  margin: 8px 0 0;
}
</style>
