<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { PageHeader } from '@kroker/ui'
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ModeChip } from '@kroker/ui'
import Button from '@kroker/ui/components/button/Button.vue'
import { dataPlane, getGatewayToken } from '../../api/clients'
import type { components } from '../../api/generated/data-plane/schema'
import type { paths as DataPlanePaths } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { kindGlyph, kindLabel, sizeLabel } from './artifacts.adapter'

type ArtifactSummary = components['schemas']['ArtifactSummary']
type Artifact = components['schemas']['Artifact']
type ArtifactKindQuery = DataPlanePaths['/artifacts']['get']['parameters']['query']['kind']

const KIND_CHIPS: { value: ArtifactKindQuery; label: string }[] = [
  { value: 'All', label: 'All' },
  { value: 'Spec', label: 'Spec' },
  { value: 'Plan', label: 'Plan' },
  { value: 'Requirements', label: 'Requirements' },
  { value: 'Codebase   map', label: 'Codebase map' },
  { value: 'Pull request', label: 'Pull request' },
  { value: 'Research brief', label: 'Research brief' },
  { value: 'Report', label: 'Report' },
]

const router = useRouter()
const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const selectedKind = ref<ArtifactKindQuery>('All')
const artifacts = ref<ArtifactSummary[]>([])
/** Which project's list each artifact came from: the wire row does not say. */
const projectOf = ref(new Map<string, string>())
const selectedId = ref<string | null>(null)
const selectedArtifact = ref<Artifact | null>(null)
const loading = ref(false)
const detailLoading = ref(false)
const failed = ref(false)
const partial = ref(false)
// An answer counts only while its read is still the newest one.
let listRead = 0
let detailRead = 0

const scopeProjectIds = computed(() =>
  auth.selectedProjectId ? [auth.selectedProjectId] : auth.visibleProjectIds,
)

function projectName(id: string): string {
  return auth.projects.find((p) => p.project.id === id)?.project.name ?? id
}

const scope = computed(() =>
  auth.selectedProjectId ? projectName(auth.selectedProjectId) : 'all projects',
)

const detailRows = computed(() => {
  const artifact = selectedArtifact.value
  if (!artifact) return []
  return [
    { k: 'run', v: artifact.run },
    { k: 'produced by', v: 'not recorded' },
    { k: 'decision', v: artifact.status },
    { k: 'claim-check', v: 'not recorded' },
    { k: 'size', v: sizeLabel(artifact.body) },
  ]
})

function clearSelection(): void {
  detailRead++
  selectedId.value = null
  selectedArtifact.value = null
  detailLoading.value = false
}

async function loadArtifacts(): Promise<void> {
  const read = ++listRead
  const projectIds = scopeProjectIds.value
  const kind = selectedKind.value
  clearSelection()
  failed.value = false
  partial.value = false
  if (projectIds.length === 0) {
    artifacts.value = []
    loading.value = false
    return
  }
  loading.value = true
  const results = await Promise.all(
    projectIds.map(async (project) => {
      try {
        await auth.ensureGatewayToken()
        const { data, response } = await dataPlane.GET('/artifacts', {
          params: { query: { project, kind } },
        })
        return { project, items: response.ok && data ? data.items : null }
      } catch {
        return { project, items: null }
      }
    }),
  )
  if (read !== listRead) return
  const rows = new Map<string, ArtifactSummary>()
  const owners = new Map<string, string>()
  for (const { project, items } of results) {
    for (const item of items ?? []) {
      if (rows.has(item.id)) continue
      rows.set(item.id, item)
      owners.set(item.id, project)
    }
  }
  artifacts.value = Array.from(rows.values())
  projectOf.value = owners
  const missed = results.filter((r) => r.items === null).length
  failed.value = missed === results.length
  partial.value = missed > 0 && !failed.value
  loading.value = false
  const first = artifacts.value[0]
  if (first) void openArtifact(first.id)
}

async function openArtifact(id: string): Promise<void> {
  const read = ++detailRead
  selectedId.value = id
  selectedArtifact.value = null
  detailLoading.value = true
  let problem = 'Could not load artifact'
  try {
    await auth.ensureGatewayToken()
    const {
      data,
      response,
      error: err,
    } = await dataPlane.GET('/artifacts/{artifact_id}', {
      params: { path: { artifact_id: id } },
    })
    if (read !== detailRead) return
    if (response.ok && data) {
      selectedArtifact.value = data
      detailLoading.value = false
      return
    }
    problem = err?.detail ?? err?.title ?? problem
  } catch {
    if (read !== detailRead) return
  }
  detailLoading.value = false
  ui.toast(problem, 'failed')
}

function selectKind(kind: ArtifactKindQuery): void {
  selectedKind.value = kind
}

function openChatForRun(runId: string): void {
  const match = shell.threads.find((t) => t.run_id === runId)
  void router.push(match ? `/chat/${match.id}` : '/chat')
}

function showOnGraph(runId: string): void {
  void router.push(`/runs/${runId}`)
}

async function downloadArtifact(artifact: Artifact): Promise<void> {
  try {
    await auth.ensureGatewayToken()
    const token = getGatewayToken()
    const headers: Record<string, string> = {}
    if (token) headers.Authorization = `Bearer ${token}`

    const base =
      typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null'
        ? `${window.location.origin}/data/v1`
        : '/data/v1'
    const res = await globalThis.fetch(
      `${base}/artifacts/${encodeURIComponent(artifact.id)}/content`,
      { headers },
    )
    if (!res.ok) {
      ui.toast('Could not download artifact', 'failed')
      return
    }
    const contentType = res.headers.get('content-type') ?? ''
    const rawText = contentType.includes('application/json')
      ? ((await res.json()) as string)
      : await res.text()
    const blob = new Blob([rawText], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${artifact.id}.md`
    link.click()
    URL.revokeObjectURL(url)
    ui.toast('Artifact downloaded', 'done')
  } catch {
    ui.toast('Could not download artifact', 'failed')
  }
}

onMounted(() => {
  void loadArtifacts()
})

watch([selectedKind, scopeProjectIds], () => {
  void loadArtifacts()
})
</script>

<template>
  <main class="artifacts" data-testid="p7-artifacts-view">
    <div class="column">
      <PageHeader class="page-head" title="Artifacts" subtitle-testid="artifacts-lede">
        <template #subtitle>
          What the runs in {{ scope }} produced: specs, plans, briefs, pull requests and reports.
          Each one links back to its chat.
        </template>
      </PageHeader>
      <div class="chips" role="group" aria-label="Filter artifacts by kind">
        <button
          v-for="chip in KIND_CHIPS"
          :key="chip.value"
          type="button"
          class="chip"
          :aria-pressed="selectedKind === chip.value"
          :data-testid="`artifact-chip-${chip.label.toLowerCase().replace(/\s+/g, '-')}`"
          @click="selectKind(chip.value)"
        >
          {{ chip.label }}
        </button>
      </div>

      <div class="scroll">
        <StateNote kind="loading" v-if="loading">Loading artifacts…</StateNote>
        <StateNote kind="error" v-else-if="failed" data-testid="artifacts-error">
          The artifacts could not be loaded.
        </StateNote>
        <template v-else>
          <StateNote kind="error" v-if="partial" data-testid="artifacts-partial">
            Some projects could not be loaded.
          </StateNote>
          <StateNote kind="empty" v-if="artifacts.length === 0" data-testid="artifacts-empty">
            No artifacts found for this filter.
          </StateNote>
          <div v-else class="list" data-testid="artifacts-list">
            <button
              v-for="item in artifacts"
              :key="item.id"
              type="button"
              class="row"
              :aria-current="selectedId === item.id"
              :data-testid="`artifact-row-${item.id}`"
              @click="openArtifact(item.id)"
            >
              <span class="glyph" aria-hidden="true" data-testid="artifact-row-glyph">{{
                kindGlyph(item.kind)
              }}</span>
              <span class="what">
                <span class="title" :title="item.title">{{ item.title }}</span>
                <span class="sub" :title="`${kindLabel(item.kind)} · ${item.run} · ${item.status}`">
                  <ModeChip
                    v-if="shell.runs[item.run]"
                    :mode="shell.runs[item.run].mode"
                    :data-testid="`artifact-mode-chip-${item.id}`"
                  />
                  {{ kindLabel(item.kind) }} · {{ item.run }} · {{ item.status }}
                </span>
              </span>
              <span class="by" data-testid="artifact-row-by">not recorded</span>
              <span class="when" data-testid="artifact-row-when">not recorded</span>
            </button>
          </div>
        </template>
      </div>
    </div>

    <aside class="detail" data-testid="artifacts-detail">
      <StateNote kind="loading" v-if="detailLoading">Loading artifact…</StateNote>
      <div v-else-if="selectedArtifact" class="detail-column">
        <div>
          <div class="detail-kind" data-testid="artifact-detail-kind">
            {{ kindLabel(selectedArtifact.kind) }} ·
            {{ projectName(projectOf.get(selectedArtifact.id) ?? '') }}
          </div>
          <h2 data-testid="artifact-detail-title">{{ selectedArtifact.title }}</h2>
        </div>
        <div class="body" tabindex="0" data-testid="artifact-detail-body">
          {{ selectedArtifact.body }}
        </div>
        <dl class="rows">
          <div
            v-for="row in detailRows"
            :key="row.k"
            class="detail-row"
            data-testid="artifact-detail-row"
            :data-key="row.k"
          >
            <dt>{{ row.k }}</dt>
            <dd data-testid="artifact-detail-value">{{ row.v }}</dd>
          </div>
        </dl>
        <div class="actions">
          <Button
            variant="primary"
            data-testid="artifact-open-chat"
            @click="openChatForRun(selectedArtifact.run)"
          >
            Open the chat
          </Button>
          <Button data-testid="artifact-show-graph" @click="showOnGraph(selectedArtifact.run)">
            Show on the graph
          </Button>
          <Button data-testid="artifact-download" @click="downloadArtifact(selectedArtifact)">
            Download
          </Button>
        </div>
        <p class="note" data-testid="artifact-detail-note">
          Stored by claim-check (FR-702); the chat and the run hold a reference, not a copy.
        </p>
      </div>
      <StateNote kind="empty" v-else data-testid="artifact-detail-empty">
        Select an artifact to inspect its body and provenance.
      </StateNote>
    </aside>
  </main>
</template>

<style scoped>
.artifacts {
  display: flex;
  height: 100%;
  min-height: 0;
  color: var(--ink-primary);
}
.column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
  padding: 24px 20px 0 36px;
}
.page-head {
  margin-bottom: 16px;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: var(--space-3);
}
.chip {
  padding: 5px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: transparent;
  color: var(--ink-secondary);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  cursor: pointer;
}
.chip[aria-pressed='true'] {
  border-color: var(--line-strong);
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding-bottom: 24px;
}
.list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.row {
  flex: none;
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr) 130px 90px;
  gap: var(--space-3);
  align-items: center;
  padding: 11px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: transparent;
  color: var(--ink-primary);
  font-family: var(--font-sans);
  text-align: left;
  cursor: pointer;
}
/* Drawn inside the row: the list scrolls, so an outer ring would be cut off. */
.row:focus-visible {
  outline-offset: -2px;
}
.row[aria-current='true'] {
  border-color: var(--line-strong);
  background: var(--ground-raised);
}
.glyph {
  width: 26px;
  height: 26px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-7);
  background: var(--ground-raised);
  color: var(--ink-secondary);
}
.what {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.title,
.sub {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.title {
  font-size: var(--text-14);
  font-weight: 500;
}
.sub {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.by {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.when {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  text-align: right;
}
.error {
  margin: 0 0 var(--space-2);
  font-size: var(--text-md);
  color: var(--ink-muted);
}
.error {
  color: var(--status-failed);
}
.detail {
  flex: none;
  width: 560px;
  box-sizing: border-box;
  overflow: auto;
  padding: 24px 28px 32px;
  border-left: 1px solid var(--line);
  background: var(--ground-shell);
}
.detail-column {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.detail-kind {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
h2 {
  margin: 6px 0 0;
  font-size: var(--text-20);
  font-weight: 600;
  overflow-wrap: anywhere;
}
.body {
  max-height: 45vh;
  overflow: auto;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-canvas);
  font-size: var(--text-md);
  line-height: 1.6;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.rows {
  margin: 0;
}
.detail-row {
  display: flex;
  gap: var(--space-3);
  padding: 7px 0;
  border-top: 1px solid var(--line);
  font-size: var(--text-md);
}
dt {
  flex: none;
  width: 110px;
  color: var(--ink-muted);
}
dd {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.note {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-muted);
}
</style>
