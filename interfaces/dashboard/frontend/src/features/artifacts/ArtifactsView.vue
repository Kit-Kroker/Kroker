<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { dataPlane, getGatewayToken } from '../../api/clients'
import type { components } from '../../api/generated/data-plane/schema'
import type { paths as DataPlanePaths } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'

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
const selectedArtifact = ref<Artifact | null>(null)
const loading = ref(false)
const detailLoading = ref(false)
const error = ref<string | null>(null)

const scopeProjectIds = computed(() =>
  auth.selectedProjectId ? [auth.selectedProjectId] : auth.visibleProjectIds,
)

function kindLabel(kind: string): string {
  return kind.replace(/\s+/g, ' ').trim()
}

async function loadArtifacts(): Promise<void> {
  const projectIds = scopeProjectIds.value
  if (projectIds.length === 0) {
    artifacts.value = []
    return
  }
  loading.value = true
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const responses = await Promise.all(
      projectIds.map((project) =>
        dataPlane.GET('/artifacts', {
          params: { query: { project, kind: selectedKind.value } },
        }),
      ),
    )
    const deduped = new Map<string, ArtifactSummary>()
    for (const res of responses) {
      if (res.response.ok && res.data) {
        for (const item of res.data.items) {
          deduped.set(item.id, item)
        }
      }
    }
    artifacts.value = Array.from(deduped.values())
  } catch {
    error.value = 'Failed to load artifacts'
    artifacts.value = []
  } finally {
    loading.value = false
  }
}

async function openArtifact(id: string): Promise<void> {
  detailLoading.value = true
  try {
    await auth.ensureGatewayToken()
    const {
      data,
      response,
      error: err,
    } = await dataPlane.GET('/artifacts/{artifact_id}', {
      params: { path: { artifact_id: id } },
    })
    if (!response.ok || !data) {
      ui.toast(err?.detail ?? err?.title ?? 'Could not load artifact', 'failed')
      return
    }
    selectedArtifact.value = data
  } finally {
    detailLoading.value = false
  }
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
  <section class="artifacts-view" data-testid="p7-artifacts-view">
    <header class="artifacts-header">
      <h1 class="artifacts-title">Artifacts</h1>
      <div class="kind-chips" role="tablist" aria-label="Filter artifacts by kind">
        <button
          v-for="chip in KIND_CHIPS"
          :key="chip.value"
          type="button"
          class="kind-chip"
          :class="{ active: selectedKind === chip.value }"
          :data-testid="`artifact-chip-${chip.label.toLowerCase().replace(/\s+/g, '-')}`"
          @click="selectKind(chip.value)"
        >
          {{ chip.label }}
        </button>
      </div>
    </header>

    <div class="artifacts-layout">
      <div class="artifacts-list-pane">
        <p v-if="loading" class="artifacts-muted">Loading artifacts…</p>
        <p v-else-if="error" class="artifacts-error">{{ error }}</p>
        <p v-else-if="artifacts.length === 0" class="artifacts-muted" data-testid="artifacts-empty">
          No artifacts found for this filter.
        </p>

        <ul v-else class="artifacts-list" data-testid="artifacts-list">
          <li v-for="item in artifacts" :key="item.id">
            <button
              type="button"
              class="artifact-row"
              :class="{ selected: selectedArtifact?.id === item.id }"
              :data-testid="`artifact-row-${item.id}`"
              @click="openArtifact(item.id)"
            >
              <div class="artifact-row-top">
                <span class="artifact-kind">{{ kindLabel(item.kind) }}</span>
                <span class="artifact-run mono">{{ item.run }}</span>
              </div>
              <div class="artifact-row-title">{{ item.title }}</div>
              <div class="artifact-row-status">{{ item.status }}</div>
            </button>
          </li>
        </ul>
      </div>

      <aside class="artifacts-detail-pane" data-testid="artifacts-detail">
        <p v-if="detailLoading" class="artifacts-muted">Loading artifact…</p>
        <template v-else-if="selectedArtifact">
          <header class="detail-header">
            <div class="detail-meta">
              <span class="artifact-kind">{{ kindLabel(selectedArtifact.kind) }}</span>
              <span class="mono artifact-run">{{ selectedArtifact.run }}</span>
            </div>
            <h2 class="detail-title" data-testid="artifact-detail-title">
              {{ selectedArtifact.title }}
            </h2>
            <p class="artifact-row-status" data-testid="artifact-detail-status">
              {{ selectedArtifact.status }}
            </p>
            <div class="detail-actions">
              <button
                type="button"
                class="btn-secondary"
                data-testid="artifact-open-chat"
                @click="openChatForRun(selectedArtifact.run)"
              >
                Open the chat
              </button>
              <button
                type="button"
                class="btn-secondary"
                data-testid="artifact-show-graph"
                @click="showOnGraph(selectedArtifact.run)"
              >
                Show on the graph
              </button>
              <button
                type="button"
                class="btn-primary"
                data-testid="artifact-download"
                @click="downloadArtifact(selectedArtifact)"
              >
                Download
              </button>
            </div>
          </header>
          <pre class="detail-body" data-testid="artifact-detail-body">{{
            selectedArtifact.body
          }}</pre>
        </template>
        <p v-else class="artifacts-muted" data-testid="artifact-detail-empty">
          Select an artifact to inspect its body and provenance.
        </p>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.artifacts-view {
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  height: 100%;
  box-sizing: border-box;
}

.artifacts-header {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.artifacts-title {
  margin: 0;
  font-size: var(--text-xl);
  color: var(--ink-primary);
}

.kind-chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.kind-chip {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.kind-chip.active {
  border-color: var(--accent);
  color: var(--ink-primary);
}

.artifacts-layout {
  display: grid;
  grid-template-columns: minmax(280px, 380px) minmax(0, 1fr);
  gap: var(--space-4);
  flex: 1;
  min-height: 0;
}

.artifacts-list-pane,
.artifacts-detail-pane {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-3);
  overflow-y: auto;
}

.artifacts-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.artifact-row {
  width: 100%;
  text-align: left;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-shell);
  color: var(--ink-primary);
  display: flex;
  flex-direction: column;
  gap: 4px;
  cursor: pointer;
}

.artifact-row.selected {
  border-color: var(--accent);
}

.artifact-row-top,
.detail-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.artifact-kind {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.artifact-run {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.artifact-row-title,
.detail-title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-primary);
}

.artifact-row-status,
.artifacts-muted {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.artifacts-error {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.detail-header {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--line);
}

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.detail-body {
  margin: var(--space-3) 0 0;
  white-space: pre-wrap;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.mono {
  font-family: var(--font-mono);
}

.btn-primary,
.btn-secondary {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  cursor: pointer;
  border: 1px solid var(--line);
}

.btn-primary {
  background: var(--accent);
  color: var(--ink-on-accent);
  border-color: var(--accent);
}

.btn-secondary {
  background: var(--ground-shell);
  color: var(--ink-primary);
}
</style>
