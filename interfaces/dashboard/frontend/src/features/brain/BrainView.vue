<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import RecallPanel from '../../shared/RecallPanel.vue'
import BrainDocumentsTab from './BrainDocumentsTab.vue'
import BrainQuarantineTab from './BrainQuarantineTab.vue'
import BrainRecentTab from './BrainRecentTab.vue'

type BrainSpace = components['schemas']['BrainSpace']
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

const activeTab = ref<BrainTab>(
  route.query.tab === 'edits' || route.query.tab === 'quarantine' || route.query.tab === 'recall'
    ? route.query.tab
    : 'documents',
)
const authorFilter = ref<AuthorFilter>('everyone')

const spaces = ref<BrainSpace[]>([])
const selectedSpaceId = ref<string | null>(null)
const undecided = ref(0)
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

watch(activeProjectId, () => {
  void loadSpaces()
  void loadQuarantineCount()
})

onMounted(() => {
  void loadSpaces()
  void loadQuarantineCount()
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
      <BrainRecentTab
        v-if="activeTab === 'edits'"
        :project-id="activeProjectId"
        :author-filter="authorFilter"
        :can-mutate="canMutate"
        :is-project-owner="isProjectOwner"
      />

      <BrainQuarantineTab
        v-else-if="activeTab === 'quarantine'"
        :project-id="activeProjectId"
        :can-mutate="canMutate"
        @undecided="undecided = $event"
      />

      <section v-else class="recall-tab" data-testid="brain-recall-tab">
        <RecallPanel
          v-if="activeProjectId"
          :project-id="activeProjectId"
          :ensure-token="() => auth.ensureGatewayToken()"
        />
        <p v-else class="muted">Select a project to see its recall.</p>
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
}

.recall-tab {
  padding: 18px 36px 28px;
}

.muted {
  margin: 0;
  font-size: var(--text-md);
  color: var(--ink-muted);
}
</style>
