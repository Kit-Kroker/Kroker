<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { PageHeader } from '@kroker/ui'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import CatalogCard from '@kroker/ui/components/catalog_card/CatalogCard.vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { historyRows, type HistoryRow } from './graphs.adapter'
import NewGraphModal from './NewGraphModal.vue'

type ShippedGraphs = components['schemas']['ShippedGraphs']
type Pipeline = components['schemas']['Pipeline']
type PipelineVersion = components['schemas']['PipelineVersion']

const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const shipped = ref<ShippedGraphs | null>(null)
const failed = ref(false)
const pipelines = ref<Pipeline[]>([])
const versions = ref<Record<string, PipelineVersion[]>>({})
const history = ref<'loading' | 'ready' | 'failed'>('loading')
const creating = ref(false)
const pinning = ref(false)

const rows = computed(() => historyRows(pipelines.value, versions.value))

async function loadShipped(): Promise<void> {
  try {
    const res = await controlPlane.GET('/graphs/shipped')
    if (res.error || !res.data) failed.value = true
    else shipped.value = res.data
  } catch {
    failed.value = true
  }
}

async function loadHistory(): Promise<void> {
  try {
    const listed = await controlPlane.GET('/pipelines')
    if (listed.error || !listed.data) {
      history.value = 'failed'
      return
    }
    const items = listed.data.items
    pipelines.value = items
    const read = await Promise.all(
      items.map((p) =>
        controlPlane.GET('/pipelines/{pipeline_id}/versions', {
          params: { path: { pipeline_id: p.id } },
        }),
      ),
    )
    if (read.some((r) => r.error || !r.data)) {
      history.value = 'failed'
      return
    }
    versions.value = Object.fromEntries(items.map((p, i) => [p.id, read[i].data?.items ?? []]))
    history.value = 'ready'
  } catch {
    history.value = 'failed'
  }
}

async function makeLive(row: HistoryRow): Promise<void> {
  if (pinning.value) return
  pinning.value = true
  const path = { pipeline_id: row.pipelineId }
  try {
    // The write is guarded by the ETag of the definition as it reads now.
    const read = await controlPlane.GET('/pipelines/{pipeline_id}', { params: { path } })
    if (read.error) {
      ui.toast(read.error.detail ?? 'Could not make it live.', 'failed')
      return
    }
    const etag = read.response.headers.get('ETag') ?? read.data?.draft?.etag ?? '"0"'
    const res = await controlPlane.PUT('/pipelines/{pipeline_id}/live', {
      params: { path, header: { 'If-Match': etag } },
      body: { version: row.versionId },
    })
    if (res.response.status === 412) {
      ui.toast('The pipeline changed elsewhere — reloaded', 'failed')
    } else if (res.error) {
      ui.toast(res.error.detail ?? 'Could not make it live.', 'failed')
      return
    } else {
      ui.toast(
        `New runs now pin ${row.shortSha} · runs in flight keep the version they started on`,
        'done',
      )
    }
    await loadHistory()
  } catch {
    ui.toast('Could not make it live.', 'failed')
  } finally {
    pinning.value = false
  }
}

onMounted(() => {
  void loadShipped()
  void loadHistory()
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
  <main data-screen-label="Graphs" class="view">
    <div class="column" data-testid="graphs-view">
      <PageHeader class="page-head" title="Graphs">
        <template #subtitle>
          Shipped graphs. Each saved version is stored by content_sha; layout is excluded.
        </template>
      </PageHeader>

      <StateNote kind="error" v-if="failed" data-testid="graphs-load-error">
        The graphs could not be loaded.
      </StateNote>
      <StateNote kind="loading" v-else-if="!shipped" data-testid="graphs-loading"
        >loading…</StateNote
      >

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
          <button type="button" class="new" data-testid="new-graph-card" @click="creating = true">
            <span class="plus" aria-hidden="true">+</span>
            <span class="new-title">New graph</span>
            <span class="new-text">Start blank or copy an existing graph</span>
          </button>
        </div>

        <div class="history-head">
          <h2 class="history-title">Definition history</h2>
          <span class="history-sub"
            >every saved version, the runs pinned to it and how they ended</span
          >
        </div>
        <p class="history-lede">
          New runs pin the live version. Making an older version live changes what new runs pin;
          runs in flight keep theirs.
        </p>
        <StateNote kind="error" v-if="history === 'failed'" data-testid="history-error">
          The history could not be loaded.
        </StateNote>
        <StateNote kind="loading" v-else-if="history === 'loading'">loading…</StateNote>
        <StateNote kind="empty" v-else-if="!rows.length" data-testid="history-empty">
          No published versions yet.
        </StateNote>
        <div v-else class="history-scroll">
          <div class="history" data-testid="definition-history">
            <div class="history-cols">
              <span>content_sha</span><span>Graph</span><span>What changed</span
              ><span>Saved by</span><span class="num">Runs</span><span>Completed</span><span></span>
            </div>
            <div
              v-for="r in rows"
              :key="r.key"
              class="history-row"
              data-testid="history-row"
              :data-key="r.key"
              :data-live="r.live"
            >
              <span class="mono" data-testid="history-sha" :title="r.sha">{{ r.shortSha }}</span>
              <span class="mono graph" data-testid="history-graph">{{ r.graph }}</span>
              <span class="what" data-testid="history-what">
                <span class="quiet">not recorded</span>
                <span class="when">{{ r.savedAt.slice(0, 10) }}</span>
              </span>
              <span class="by" data-testid="history-by">{{ r.by }}</span>
              <span class="mono num" data-testid="history-runs">{{ r.runs ?? '—' }}</span>
              <span v-if="r.completed === null" data-testid="history-completed">—</span>
              <span v-else class="completed" data-testid="history-completed">
                <span class="bar"
                  ><span class="fill" :style="{ width: `${r.completed}%` }"></span
                ></span>
                <span class="mono pct">{{ r.completed }}%</span>
              </span>
              <span class="act">
                <span v-if="r.live" class="live" data-testid="history-live">● live</span>
                <button
                  v-else-if="auth.canJudge"
                  type="button"
                  class="make-live"
                  data-testid="history-make-live"
                  :disabled="pinning"
                  @click="makeLive(r)"
                >
                  Make live
                </button>
              </span>
            </div>
          </div>
        </div>
      </template>
    </div>

    <aside v-if="shipped" class="config" data-testid="config-panel">
      <h2 class="config-title">PipelineConfig</h2>
      <p class="config-lede">
        Roles, gates and limits a run reads. Not part of the graph’s content_sha.
      </p>
      <ul class="checks">
        <li
          v-for="c in shipped.checks"
          :key="c.name"
          class="check"
          data-testid="config-check"
          :data-state="c.passed ? 'pass' : 'fail'"
        >
          <span class="mark" aria-hidden="true">{{ c.passed ? '✓' : '✕' }}</span>
          <span class="check-name">{{ c.name }}</span>
          <span class="check-state">{{ c.passed ? 'pass' : 'fail' }}</span>
        </li>
      </ul>
      <section
        v-for="s in shipped.sections"
        :key="s.title"
        data-testid="config-section"
        class="section"
      >
        <div class="section-head">
          <h3 class="section-title" data-testid="config-section-title">{{ s.title }}</h3>
          <span v-if="s.note" class="section-note">{{ s.note }}</span>
        </div>
        <div v-for="row in s.rows" :key="row.k" class="row" data-testid="config-row">
          <span class="k">{{ row.k }}</span>
          <span class="v">{{ formatRowValue(row.v) }}</span>
        </div>
      </section>
    </aside>

    <NewGraphModal :open="creating" :pipelines="pipelines" @close="creating = false" />
  </main>
</template>

<style scoped>
.view {
  height: 100%;
  min-width: 0;
  min-height: 0;
  display: flex;
}
.column {
  flex: 1;
  min-width: 0;
  overflow: auto;
  padding: 28px 36px 40px;
}
.page-head {
  margin-bottom: 22px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}
.new {
  min-height: 200px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: 18px 20px;
  border: 1.5px dashed var(--line-strong);
  border-radius: var(--radius-lg);
  background: none;
  color: var(--ink-primary);
  cursor: pointer;
}
.new:hover {
  border-color: var(--ink-muted);
}
.plus {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-10);
  font-size: var(--text-20);
  color: var(--ink-secondary);
}
.new-title {
  font-size: var(--text-lg);
  font-weight: 600;
}
.new-text {
  font-size: var(--text-md);
  color: var(--ink-secondary);
  text-align: center;
}
.history-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin: 34px 0 4px;
}
.history-title {
  margin: 0;
  font-size: var(--text-16);
  font-weight: 600;
}
.history-sub {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.history-lede {
  margin: 0 0 14px;
  font-size: var(--text-md);
  color: var(--ink-secondary);
}
.history-scroll {
  overflow-x: auto;
}
.history {
  display: grid;
  grid-template-columns: 120px 150px minmax(0, 1fr) 150px 70px 150px 110px;
  column-gap: var(--space-3);
  row-gap: var(--space-1);
  min-width: 960px;
}
.history-cols,
.history-row {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  align-items: center;
}
.history-cols {
  padding: 0 16px var(--space-1);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.history-row {
  padding: 11px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
  font-size: var(--text-md);
}
.history-row[data-live='true'] {
  border-color: var(--line-strong);
}
.mono {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}
.graph,
.by {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.graph,
.by {
  color: var(--ink-secondary);
}
.by {
  font-size: var(--text-sm);
}
.num {
  text-align: right;
}
.what {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.quiet {
  color: var(--ink-muted);
}
.when {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.completed {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.bar {
  flex: 1;
  height: 4px;
  overflow: hidden;
  border-radius: var(--radius-2);
  background: var(--ground-raised);
}
.fill {
  display: block;
  height: 100%;
  background: var(--status-done);
}
.pct {
  flex: none;
  min-width: 34px;
}
.act {
  display: flex;
  justify-content: flex-end;
}
.live {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--status-done);
}
.make-live {
  padding: 5px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  white-space: nowrap;
  cursor: pointer;
}
.config {
  flex: none;
  width: 460px;
  overflow: auto;
  padding: 28px 24px 40px;
  border-left: 1px solid var(--line);
  background: var(--ground-shell);
}
.config-title {
  margin: 0;
  font-size: var(--text-16);
  font-weight: 600;
}
.config-lede {
  margin: 6px 0 16px;
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}
.checks {
  list-style: none;
  margin: 0 0 20px;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.check {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
}
.check-name {
  flex: 1;
  min-width: 0;
  font-size: var(--text-md);
  font-weight: 500;
  overflow-wrap: anywhere;
}
.check-state {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}
.mark,
.check-state {
  color: var(--status-done);
}
.check[data-state='fail'] {
  border-color: var(--status-failed);
}
.check[data-state='fail'] .mark,
.check[data-state='fail'] .check-state {
  color: var(--status-failed);
}
.section {
  margin-bottom: 18px;
}
.section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--space-2);
  margin-bottom: 6px;
}
.section-title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
}
.section-note {
  font-size: var(--text-11-5);
  color: var(--ink-muted);
}
.row {
  display: flex;
  gap: 10px;
  padding: 6px 0;
  border-top: 1px solid var(--line);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}
.k {
  flex: none;
  width: 150px;
  overflow-wrap: anywhere;
  color: var(--ink-muted);
}
.v {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
  color: var(--ink-secondary);
}
.new:focus-visible,
.make-live:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}
</style>
