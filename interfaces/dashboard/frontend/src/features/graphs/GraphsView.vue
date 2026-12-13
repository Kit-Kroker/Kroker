<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import CatalogCard from '@kroker/ui/components/catalog_card/CatalogCard.vue'
import { controlPlane } from '../../api/clients'
import type { components, operations } from '../../api/generated/control-plane/schema'

type ShippedGraphs = components['schemas']['ShippedGraphs']
type PipelineList =
  operations['factory_listPipelines']['responses'][200]['content']['application/json']
type PipelineItem = PipelineList['items'][number]

const router = useRouter()
const shipped = ref<ShippedGraphs | null>(null)
const pipelines = ref<PipelineItem[]>([])
const failed = ref(false)

onMounted(async () => {
  try {
    const [shippedRes, pipelinesRes] = await Promise.all([
      controlPlane.GET('/graphs/shipped'),
      controlPlane.GET('/pipelines'),
    ])
    if (shippedRes.error || !shippedRes.data) {
      failed.value = true
      return
    }
    shipped.value = shippedRes.data
    pipelines.value = pipelinesRes.data?.items ?? []
  } catch {
    failed.value = true
  }
})

function openInDesign(sha: string) {
  void router.push(`/graphs/${sha}`)
}

function formatRowValue(val: unknown): string {
  if (val === null || val === undefined) return 'not measured'
  return String(val)
}
</script>

<template>
  <main data-testid="graphs-view" data-screen-label="Graphs" class="view">
    <div class="head-row">
      <h1 class="title">Graphs</h1>
      <span v-if="shipped" class="summary">{{ shipped.graphs.length }} shipped</span>
    </div>

    <div v-if="failed" class="state" data-testid="graphs-load-error">
      The graphs could not be loaded.
    </div>
    <div v-else-if="!shipped" class="state" data-testid="graphs-loading">loading…</div>

    <template v-else>
      <div class="cards">
        <CatalogCard
          v-for="g in shipped.graphs"
          :key="g.sha"
          kicker="shipped graph"
          :name="g.name"
          :sha="g.sha"
          :description="null"
          :when="null"
          :counts="[
            { label: 'nodes', n: g.nodes },
            { label: 'gates', n: g.gates },
            { label: 'edges', n: g.edges },
          ]"
          :action="{ label: 'Open in Design' }"
          @act="openInDesign(g.sha)"
        />
      </div>

      <section class="panel" data-testid="config-panel">
        <h2 class="panel-title">PipelineConfig</h2>
        <ul class="checks">
          <li
            v-for="c in shipped.checks"
            :key="c.name"
            class="check"
            data-testid="config-check"
            :data-state="c.passed ? 'pass' : 'fail'"
          >
            <span class="check-name">{{ c.name }}</span>
            <span class="check-text">{{ c.passed ? 'passed' : 'failed' }}</span>
          </li>
        </ul>
        <div class="sections">
          <section
            v-for="s in shipped.sections"
            :key="s.title"
            class="section"
            data-testid="config-section"
          >
            <h3 class="section-title" data-testid="config-section-title">{{ s.title }}</h3>
            <p v-if="s.note" class="section-note">{{ s.note }}</p>
            <div v-for="row in s.rows" :key="row.k" class="row" data-testid="config-row">
              <span class="k">{{ row.k }}</span>
              <span class="v">{{ formatRowValue(row.v) }}</span>
            </div>
          </section>
        </div>
      </section>

      <section
        v-if="pipelines.length > 0"
        class="panel history-panel"
        data-testid="definition-history"
      >
        <h2 class="panel-title">Definition history</h2>
        <table class="history-table">
          <thead>
            <tr>
              <th>Definition</th>
              <th>Scope</th>
              <th>Live version</th>
              <th>Last change</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in pipelines" :key="p.id" data-testid="history-row">
              <td class="mono">{{ p.name }}</td>
              <td>{{ p.scope }}</td>
              <td class="mono">{{ p.live?.version ?? 'none' }}</td>
              <td class="mono">{{ p.last_change?.version ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>
  </main>
</template>

<style scoped>
.view {
  flex: 1;
  overflow: auto;
  padding: 20px 20px 40px;
}
.head-row {
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin: 0 0 14px;
}
.title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--ink-primary);
}
.summary {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-muted);
}
.state {
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 12px;
}
.cards {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.panel {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 14px 16px;
  max-width: 720px;
  background: var(--ground-1);
  margin-bottom: 16px;
}
.panel-title {
  margin: 0 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-primary);
}
.checks {
  list-style: none;
  margin: 0 0 14px;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.check {
  display: flex;
  gap: 10px;
  align-items: baseline;
}
.check-name {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-primary);
  min-width: 150px;
}
.check-text {
  font-size: 11.5px;
  color: var(--ink-secondary);
}
.check[data-state='fail'] .check-name {
  color: var(--status-failed);
}
.check[data-state='pass'] .check-name::before {
  content: '✓ ';
  color: var(--status-done);
}
.sections {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.section {
  border-top: 1px solid var(--line);
  padding-top: 10px;
}
.section-title {
  margin: 0 0 2px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-primary);
}
.section-note {
  margin: 0 0 8px;
  font-size: 11px;
  color: var(--ink-muted);
}
.row {
  display: flex;
  gap: 12px;
  font-size: 11.5px;
  padding: 1px 0;
}
.row .k {
  font-family: var(--font-mono);
  color: var(--ink-muted);
  min-width: 220px;
}
.row .v {
  color: var(--ink-secondary);
}
.history-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.history-table th {
  text-align: left;
  color: var(--ink-muted);
  font-weight: 500;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
}
.history-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
  color: var(--ink-primary);
}
.mono {
  font-family: var(--font-mono);
}
</style>
