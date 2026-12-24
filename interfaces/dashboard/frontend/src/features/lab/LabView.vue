<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import LabCaseSetsTab from './LabCaseSetsTab.vue'
import LabExperimentsTab from './LabExperimentsTab.vue'
import LabHealthTab from './LabHealthTab.vue'
import LabIslandsTab from './LabIslandsTab.vue'
import LabRulesTab from './LabRulesTab.vue'
import { finalistLine, type ExperimentSummary, type Finalist } from './lab.adapter'

const TABS = [
  { id: 'experiments', label: 'Experiments' },
  { id: 'islands', label: 'Islands and lineage' },
  { id: 'case-sets', label: 'Case sets' },
  { id: 'rules', label: 'Lab rules' },
  { id: 'health', label: 'Lab health' },
] as const

const auth = useAuthStore()

const activeTab = ref<(typeof TABS)[number]['id']>('experiments')
const viewAs = ref<'person' | 'agent'>('person')
const loading = ref(true)
const experimentsFailed = ref(false)
const experiments = ref<ExperimentSummary[]>([])
const islands = ref<components['schemas']['Island'][] | null>(null)
const caseSets = ref<components['schemas']['CaseSet'][] | null>(null)
const opened = ref<string | null>(null)
const rules = ref<components['schemas']['LabRules'] | null>(null)
const health = ref<components['schemas']['LabHealth'] | null>(null)
const finalists = ref<Finalist[]>([])

const viewingAsAgent = computed(() => auth.isAgentPrincipal || viewAs.value === 'agent')
const banner = computed(() => (viewingAsAgent.value ? null : finalistLine(finalists.value)))

// Each read stands alone: one that fails leaves the others on screen.
async function read<T>(get: () => Promise<{ data?: T }>): Promise<T | undefined> {
  try {
    return (await get()).data
  } catch {
    return undefined
  }
}

async function loadLab(): Promise<void> {
  try {
    await auth.ensureGatewayToken()
  } catch {
    // The reads then fail on their own and say so.
  }
  await Promise.all([
    read(() => dataPlane.GET('/lab/experiments')).then((d) => {
      experimentsFailed.value = !d
      if (d) experiments.value = d.items
    }),
    read(() => dataPlane.GET('/lab/islands')).then((d) => {
      if (d) islands.value = d.items
    }),
    read(() => dataPlane.GET('/lab/case-sets')).then((d) => {
      if (d) caseSets.value = d.items
    }),
    read(() => dataPlane.GET('/lab/rules')).then((d) => {
      if (d) rules.value = d
    }),
    read(() => dataPlane.GET('/lab/health')).then((d) => {
      if (d) health.value = d
    }),
    read(() => dataPlane.GET('/lab/finalists')).then((d) => {
      if (d) finalists.value = d.items
    }),
  ])
  loading.value = false
}

function openExperiment(id: string): void {
  opened.value = id
  activeTab.value = 'experiments'
}

onMounted(() => {
  void loadLab()
})
</script>

<template>
  <div class="lab-view" data-testid="lab-view">
    <header class="lab-header">
      <div class="title-row">
        <div>
          <h1 class="page-title">Lab</h1>
          <p class="lede" data-testid="lab-lede">
            How the factory improves itself. Agents propose and build experiments; Kroker gates,
            evaluates and records them; a person approves which finalists run on the hidden set.
            Only the hidden score publishes a new version.
          </p>
        </div>
        <span class="grow"></span>
        <div class="header-side">
          <div v-if="!auth.isAgentPrincipal" class="view-as">
            <span class="faint">View as</span>
            <div class="switch" role="group" aria-label="View as">
              <button
                type="button"
                class="switch-btn"
                :aria-pressed="!viewingAsAgent"
                data-testid="lab-view-as-person"
                @click="viewAs = 'person'"
              >
                You · DRI
              </button>
              <button
                type="button"
                class="switch-btn"
                :aria-pressed="viewingAsAgent"
                data-testid="lab-view-as-agent"
                @click="viewAs = 'agent'"
              >
                An agent session
              </button>
            </div>
          </div>
          <span class="faint" data-testid="lab-registry-note">
            Kroker SDLC bench · registry written only by Kroker
          </span>
        </div>
      </div>

      <div v-if="banner" class="banner" data-testid="lab-finalist-banner">
        <span class="grow">{{ banner }}</span>
        <router-link to="/inbox" class="banner-link">Review in Inbox →</router-link>
      </div>

      <div class="tabs" role="tablist" aria-label="Lab tabs">
        <button
          v-for="tab in TABS"
          :key="tab.id"
          type="button"
          role="tab"
          class="tab-btn"
          :aria-selected="activeTab === tab.id"
          :data-testid="`lab-tab-${tab.id}`"
          @click="activeTab = tab.id"
        >
          {{ tab.label }}
        </button>
      </div>
    </header>

    <p v-if="loading" class="faint tab-body">Loading Lab…</p>
    <LabExperimentsTab
      v-else-if="activeTab === 'experiments'"
      :experiments="experiments"
      :finalists="finalists"
      :viewing-as-agent="viewingAsAgent"
      :load-failed="experimentsFailed"
      :open="opened"
    />
    <div v-else class="tab-body">
      <LabIslandsTab
        v-if="activeTab === 'islands'"
        :islands="islands"
        :experiments="experiments"
        @open="openExperiment"
      />
      <LabCaseSetsTab
        v-else-if="activeTab === 'case-sets'"
        :case-sets="caseSets"
        :viewing-as-agent="viewingAsAgent"
      />
      <LabRulesTab
        v-else-if="activeTab === 'rules'"
        :rules="rules"
        :viewing-as-agent="viewingAsAgent"
        @published="loadLab"
      />
      <LabHealthTab v-else :health="health" :viewing-as-agent="viewingAsAgent" />
    </div>
  </div>
</template>

<style scoped>
.lab-view {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.lab-header {
  flex: none;
  padding: 24px 36px 0;
}

.title-row {
  display: flex;
  align-items: flex-end;
  gap: 16px;
}

.page-title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}

.lede {
  max-width: 900px;
  margin: 6px 0 0;
  font-size: var(--text-13-5);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.grow {
  flex: 1;
}

.header-side {
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}

.view-as {
  display: flex;
  align-items: center;
  gap: 6px;
}

.switch {
  display: flex;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-raised);
}

.switch-btn {
  padding: 5px 11px;
  border: none;
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.switch-btn[aria-pressed='true'] {
  background: var(--ground-canvas);
  color: var(--ink-primary);
}

.banner {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
  padding: 10px 14px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-10);
  background: var(--status-waiting-tint);
  font-size: var(--text-md);
}

.banner-link {
  flex: none;
  padding: 5px 12px;
  border-radius: var(--radius-7);
  background: var(--status-waiting);
  color: var(--ink-inverse);
  font-size: var(--text-sm);
  font-weight: 600;
  text-decoration: none;
}

.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 22px;
  margin-top: 16px;
  border-bottom: 1px solid var(--line);
}

.tab-btn {
  padding: 0 0 10px;
  border: none;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-14);
  font-weight: 500;
  cursor: pointer;
}

.tab-btn[aria-selected='true'] {
  border-bottom-color: var(--ink-primary);
  color: var(--ink-primary);
}

.tab-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  margin: 0;
  padding: 18px 36px 28px;
}

.faint {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
