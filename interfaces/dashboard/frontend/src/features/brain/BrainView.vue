<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { PrincipalAvatar } from '@kroker/ui'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import RecallPanel from '../../shared/RecallPanel.vue'
import { decodeClassB } from '../../shared/classB'
import BrainDocumentsTab from './BrainDocumentsTab.vue'
import BrainQuarantineTab from './BrainQuarantineTab.vue'

type BrainSpace = components['schemas']['BrainSpace']
type RunCard = components['schemas']['RunCard']
type EditRow = DataPlaneComponents['schemas']['EditRow']
type BrainTab = 'documents' | 'edits' | 'quarantine' | 'recall'
type AuthorFilter = 'everyone' | 'people' | 'agents' | 'kroker'

const TABS: { id: BrainTab; label: string }[] = [
  { id: 'documents', label: 'Documents' },
  { id: 'edits', label: 'Recent edits' },
  { id: 'quarantine', label: 'Quarantine' },
  { id: 'recall', label: 'Recall' },
]

const AUTHOR_FILTERS: { id: AuthorFilter; label: string }[] = [
  { id: 'everyone', label: 'Everyone' },
  { id: 'people', label: 'People' },
  { id: 'agents', label: 'Agents' },
  { id: 'kroker', label: 'Kroker' },
]

const route = useRoute()
const auth = useAuthStore()
const ui = useUiStore()

const activeTab = ref<BrainTab>(
  route.query.tab === 'edits' || route.query.tab === 'quarantine' || route.query.tab === 'recall'
    ? route.query.tab
    : 'documents',
)
const authorFilter = ref<AuthorFilter>('everyone')

const spaces = ref<BrainSpace[]>([])
const selectedSpaceId = ref<string | null>(null)
const edits = ref<EditRow[]>([])
const runs = ref<RunCard[]>([])
const selectedRunId = ref<string>('')
const undecided = ref(0)
const loadingEdits = ref(false)
const revertBusyId = ref<string | null>(null)
const editsError = ref<string | null>(null)

const activeProjectId = computed(
  () => auth.selectedProjectId ?? auth.projects[0]?.project.id ?? null,
)
const canMutate = computed(() => auth.canJudge && auth.canStartWork)
const isProjectOwner = computed(() => {
  if (!activeProjectId.value) return auth.isCompanyOwner
  return auth.projects.some((p) => p.project.id === activeProjectId.value && p.role === 'owner')
})
const selectedSpace = computed(
  () => spaces.value.find((s) => s.id === selectedSpaceId.value) ?? spaces.value[0] ?? null,
)

function avatarKind(kind: string): 'person' | 'kroker' | 'agent' {
  if (kind === 'agent_session' || kind === 'agent') return 'agent'
  if (kind === 'kroker') return 'kroker'
  return 'person'
}

function nextIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadSpaces(): Promise<void> {
  const project = activeProjectId.value
  if (!project) {
    spaces.value = []
    selectedSpaceId.value = null
    return
  }
  const res = await controlPlane.GET('/brain/spaces', { params: { query: { project } } })
  if (project !== activeProjectId.value) return
  if (res.response.ok && res.data) {
    spaces.value = res.data.items
    if (!selectedSpaceId.value || !res.data.items.some((s) => s.id === selectedSpaceId.value)) {
      selectedSpaceId.value = res.data.items[0]?.id ?? null
    }
  } else {
    spaces.value = []
  }
}

// The badge counts what still waits for a person; the Quarantine tab reports
// its own count once it has read the list.
async function loadQuarantineCount(): Promise<void> {
  const project = activeProjectId.value
  undecided.value = 0
  if (!project) return
  await auth.ensureGatewayToken()
  const res = await dataPlane.GET('/brain/quarantine', { params: { query: { project } } })
  if (project !== activeProjectId.value || !res.data) return
  undecided.value = res.data.items.filter((item) => item.decision === null).length
}

async function loadEdits(): Promise<void> {
  if (!activeProjectId.value) {
    edits.value = []
    return
  }
  loadingEdits.value = true
  editsError.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/brain/edits', {
      params: { query: { project: activeProjectId.value, author: authorFilter.value } },
    })
    if (res.response.ok && res.data) {
      edits.value = res.data.items
    } else {
      editsError.value = res.error?.detail ?? res.error?.title ?? 'Could not load recent edits'
      edits.value = []
    }
  } finally {
    loadingEdits.value = false
  }
}

async function loadRunsForRecall(): Promise<void> {
  const res = await controlPlane.GET('/runs', {
    params: { query: activeProjectId.value ? { project: activeProjectId.value } : {} },
  })
  if (res.response.ok && res.data) {
    runs.value = res.data.items
    if (!selectedRunId.value || !res.data.items.some((r) => r.id === selectedRunId.value)) {
      selectedRunId.value = res.data.items[0]?.id ?? ''
    }
  }
}

async function revertRecentEdit(row: EditRow): Promise<void> {
  if (!canMutate.value) return
  revertBusyId.value = row.version.id
  editsError.value = null
  try {
    await auth.ensureGatewayToken()
    if (row.document.space.protected && !isProjectOwner.value) {
      const res = await dataPlane.POST('/brain/versions/{version_id}/revert-request', {
        params: {
          path: { version_id: row.version.id },
          header: { 'Idempotency-Key': nextIdempotencyKey('revreq') },
        },
      })
      if (res.response.ok && res.data) {
        ui.toast(`Asked Owner to revert (${res.data.id})`, 'done')
      } else {
        editsError.value = res.error?.detail ?? 'Could not request Owner revert'
      }
      return
    }

    const res = await dataPlane.POST('/brain/versions/{version_id}/revert', {
      params: {
        path: { version_id: row.version.id },
        header: { 'Idempotency-Key': nextIdempotencyKey('revver') },
      },
    })
    if (res.response.ok && res.data) {
      ui.toast(`Reverted v${row.version.number} in v${res.data.number}`, 'done')
      await loadEdits()
    } else {
      editsError.value = res.error?.detail ?? 'Could not revert edit'
    }
  } finally {
    revertBusyId.value = null
  }
}

watch(activeProjectId, () => {
  void loadSpaces()
  void loadQuarantineCount()
  if (activeTab.value === 'edits') void loadEdits()
  if (activeTab.value === 'recall') void loadRunsForRecall()
})

watch([activeTab, authorFilter], ([tab]) => {
  if (tab === 'edits') void loadEdits()
  else if (tab === 'recall' && runs.value.length === 0) void loadRunsForRecall()
})

onMounted(() => {
  void loadSpaces()
  void loadQuarantineCount()
  if (activeTab.value === 'edits') void loadEdits()
  if (activeTab.value === 'recall') void loadRunsForRecall()
})
</script>

<template>
  <div class="brain-page" data-testid="brain-view">
    <header class="brain-header">
      <div class="heading">
        <div>
          <h1 class="page-title">Brain</h1>
          <p class="lede">
            Where agents and people work together: how-tos, hypotheses, decisions, discussions and
            digests. Every edit is a version with its author, and any single edit can be reverted on
            its own.
          </p>
        </div>
        <div class="zones">
          <span class="zone-chip" data-testid="brain-zone-chip">Agent zone · agents may write</span>
          <p class="system-zone-notice" data-testid="brain-zone-notice">
            No scores, statuses or verdicts live here; Kroker writes those in the system zone.
          </p>
        </div>
      </div>

      <div class="tab-row">
        <nav class="tabs" role="tablist" aria-label="Brain views">
          <button
            v-for="t in TABS"
            :key="t.id"
            type="button"
            role="tab"
            class="tab"
            :aria-selected="activeTab === t.id"
            :data-testid="`brain-tab-${t.id}`"
            @click="activeTab = t.id"
          >
            {{ t.label }}
            <span
              v-if="t.id === 'quarantine' && undecided > 0"
              class="badge"
              data-testid="brain-quarantine-badge"
            >
              {{ undecided }}
            </span>
          </button>
        </nav>
        <div class="author-filters" role="group" aria-label="Author filter">
          <span class="filter-label">Author</span>
          <button
            v-for="f in AUTHOR_FILTERS"
            :key="f.id"
            type="button"
            class="filter-pill"
            :aria-pressed="authorFilter === f.id"
            :data-testid="`brain-author-${f.id}`"
            @click="authorFilter = f.id"
          >
            {{ f.label }}
          </button>
        </div>
      </div>
    </header>

    <BrainDocumentsTab
      v-if="activeTab === 'documents'"
      :space="selectedSpace"
      :spaces="spaces"
      :author-filter="authorFilter"
      :can-mutate="canMutate"
      :is-project-owner="isProjectOwner"
      @select-space="selectedSpaceId = $event"
    />

    <div v-else class="tab-body">
      <section v-if="activeTab === 'edits'" class="edits-panel" data-testid="brain-edits-tab">
        <p v-if="loadingEdits" class="muted">Loading recent edits…</p>
        <p v-else-if="editsError" class="err">{{ editsError }}</p>
        <p v-else-if="edits.length === 0" class="muted" data-testid="brain-edits-empty">
          No recent edits for this filter.
        </p>
        <table v-else class="edits-table">
          <thead>
            <tr>
              <th>Author</th>
              <th>Type</th>
              <th>Document</th>
              <th>Version</th>
              <th>Time</th>
              <th v-if="canMutate">Action</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in edits"
              :key="`${row.version.id}-${row.time}`"
              :data-testid="`brain-edit-row-${row.version.id}`"
            >
              <td>
                <PrincipalAvatar
                  :kind="avatarKind(row.author.kind)"
                  :name="row.author.display_name ?? row.author.id"
                  :id="row.author.id"
                  size="sm"
                />
              </td>
              <td>
                <span class="type-chip" :class="{ 'is-flagged': row.type === 'flagged' }">
                  {{ row.type }}
                </span>
              </td>
              <td class="mono">{{ decodeClassB(row.document.path) }}</td>
              <td>v{{ row.version.number }}</td>
              <td class="muted">{{ row.time }}</td>
              <td v-if="canMutate">
                <button
                  type="button"
                  class="btn-secondary"
                  :disabled="revertBusyId === row.version.id"
                  :data-testid="`edit-revert-${row.version.id}`"
                  @click="revertRecentEdit(row)"
                >
                  {{
                    row.document.space.protected && !isProjectOwner
                      ? 'Ask the Owner to revert'
                      : 'Revert this edit'
                  }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <BrainQuarantineTab
        v-else-if="activeTab === 'quarantine'"
        :project-id="activeProjectId"
        :can-mutate="canMutate"
        @undecided="undecided = $event"
      />

      <section v-else class="recall-tab" data-testid="brain-recall-tab">
        <div class="recall-toolbar">
          <label class="recall-label">
            <span>Run</span>
            <select v-model="selectedRunId" class="input" data-testid="brain-recall-run-select">
              <option v-for="r in runs" :key="r.id" :value="r.id">
                {{ r.id }} · {{ decodeClassB(r.title) }}
              </option>
            </select>
          </label>
        </div>
        <RecallPanel
          v-if="selectedRunId && activeProjectId"
          :project-id="activeProjectId"
          :run-id="selectedRunId"
          :ensure-token="() => auth.ensureGatewayToken()"
        />
        <p v-else class="muted">No runs available for recall inspection.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.brain-page {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.brain-header {
  flex: none;
  padding: 24px 36px 0;
}

.heading {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}

.page-title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}

.lede {
  max-width: 880px;
  margin: 6px 0 0;
  font-size: var(--text-13-5);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.zones {
  margin-left: auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  font-size: var(--text-xs);
}

.zone-chip {
  padding: 2px 8px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-6);
  color: var(--ink-secondary);
}

.system-zone-notice {
  margin: 0;
  color: var(--ink-muted);
}

.tab-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px 22px;
  margin-top: 18px;
  border-bottom: 1px solid var(--line);
}

.tabs {
  display: flex;
  gap: 22px;
}

.tab {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 0 0 10px;
  border: none;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--ink-muted);
  font: inherit;
  font-size: var(--text-14);
  font-weight: 500;
  cursor: pointer;
}

.tab[aria-selected='true'] {
  border-bottom-color: var(--ink-primary);
  color: var(--ink-primary);
}

.badge {
  padding: 0 6px;
  border-radius: var(--radius-md);
  background: var(--status-waiting);
  color: var(--ink-inverse);
  font-size: var(--text-10-5);
  font-weight: 600;
}

.author-filters {
  display: flex;
  align-items: center;
  gap: 3px;
  padding-bottom: 8px;
}

.filter-label {
  margin-right: 4px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.filter-pill {
  padding: 3px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-muted);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.filter-pill[aria-pressed='true'] {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.tab-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 20px 36px 40px;
}

.edits-panel,
.recall-tab {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.edits-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}

.edits-table th,
.edits-table td {
  text-align: left;
  padding: 8px;
  border-bottom: 1px solid var(--line);
}

.mono {
  font-family: var(--font-mono);
}

.type-chip {
  padding: 2px 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.type-chip.is-flagged {
  border-color: var(--status-waiting);
  color: var(--status-waiting);
}

.recall-toolbar {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.recall-label {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.input {
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-xs);
}

.btn-secondary {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.muted {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.err {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
