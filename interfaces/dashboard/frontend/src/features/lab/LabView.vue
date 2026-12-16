<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { dataPlane } from '../../api/clients'
import type { components, operations } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import LabCaseSetsTab from './LabCaseSetsTab.vue'
import LabExperimentsTab from './LabExperimentsTab.vue'
import LabHealthTab from './LabHealthTab.vue'
import LabIslandsTab from './LabIslandsTab.vue'
import LabRulesTab from './LabRulesTab.vue'

type LabTab = 'experiments' | 'islands' | 'case-sets' | 'rules' | 'health'

const auth = useAuthStore()

const activeTab = ref<LabTab>('experiments')
const viewAs = ref<'person' | 'agent'>('person')
const loading = ref(false)
const experiments = ref<
  operations['lab_listExperiments']['responses'][200]['content']['application/json']['items']
>([])
const islands = ref<components['schemas']['Island'][]>([])
const caseSets = ref<components['schemas']['CaseSet'][]>([])
const rules = ref<components['schemas']['LabRules'] | null>(null)
const health = ref<components['schemas']['LabHealth'] | null>(null)
const finalists = ref<components['schemas']['Finalist'][]>([])

const viewingAsAgent = computed(() => auth.isAgentPrincipal || viewAs.value === 'agent')

async function loadLab(): Promise<void> {
  loading.value = true
  try {
    await auth.ensureGatewayToken()
    const [expRes, islRes, csRes, rulesRes, healthRes, finRes] = await Promise.all([
      dataPlane.GET('/lab/experiments'),
      dataPlane.GET('/lab/islands'),
      dataPlane.GET('/lab/case-sets'),
      dataPlane.GET('/lab/rules'),
      dataPlane.GET('/lab/health'),
      dataPlane.GET('/lab/finalists'),
    ])
    if (expRes.response.ok && expRes.data) experiments.value = expRes.data.items
    if (islRes.response.ok && islRes.data) islands.value = islRes.data.items
    if (csRes.response.ok && csRes.data) caseSets.value = csRes.data.items
    if (rulesRes.response.ok && rulesRes.data) rules.value = rulesRes.data
    if (healthRes.response.ok && healthRes.data) health.value = healthRes.data
    if (finRes.response.ok && finRes.data) finalists.value = finRes.data.items
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadLab()
})
</script>

<template>
  <div class="lab-view" data-testid="lab-view">
    <header class="lab-header">
      <div>
        <h1 class="page-title">Lab</h1>
        <p class="subtitle">deveval · registry written only by Kroker</p>
      </div>

      <div v-if="!auth.isAgentPrincipal" class="view-as" role="group" aria-label="View as">
        <span class="muted">View as:</span>
        <button
          type="button"
          class="view-btn"
          :class="{ 'is-active': !viewingAsAgent }"
          data-testid="lab-view-as-person"
          @click="viewAs = 'person'"
        >
          You · DRI
        </button>
        <button
          type="button"
          class="view-btn"
          :class="{ 'is-active': viewingAsAgent }"
          data-testid="lab-view-as-agent"
          @click="viewAs = 'agent'"
        >
          An agent session
        </button>
      </div>
    </header>

    <div
      v-if="!viewingAsAgent && finalists.length > 0"
      class="finalist-banner"
      data-testid="lab-finalist-banner"
    >
      <span>{{ finalists.length }} finalists wait on DRI today</span>
      <router-link to="/inbox" class="banner-link">Review in Inbox →</router-link>
    </div>

    <div class="tabs" role="tablist" aria-label="Lab tabs">
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'experiments'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'experiments' }"
        data-testid="lab-tab-experiments"
        @click="activeTab = 'experiments'"
      >
        Experiments
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'islands'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'islands' }"
        data-testid="lab-tab-islands"
        @click="activeTab = 'islands'"
      >
        Islands and lineage
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'case-sets'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'case-sets' }"
        data-testid="lab-tab-case-sets"
        @click="activeTab = 'case-sets'"
      >
        Case sets
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'rules'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'rules' }"
        data-testid="lab-tab-rules"
        @click="activeTab = 'rules'"
      >
        Lab rules
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="activeTab === 'health'"
        class="tab-btn"
        :class="{ 'is-active': activeTab === 'health' }"
        data-testid="lab-tab-health"
        @click="activeTab = 'health'"
      >
        Lab health
      </button>
    </div>

    <p v-if="loading" class="muted">Loading Lab…</p>
    <template v-else>
      <LabExperimentsTab
        v-if="activeTab === 'experiments'"
        :experiments="experiments"
        :viewing-as-agent="viewingAsAgent"
      />
      <LabIslandsTab v-else-if="activeTab === 'islands'" :islands="islands" />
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
      <LabHealthTab
        v-else-if="activeTab === 'health'"
        :health="health"
        :viewing-as-agent="viewingAsAgent"
      />
    </template>
  </div>
</template>

<style scoped>
.lab-view {
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.lab-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-3);
}
.page-title {
  margin: 0;
  font-size: var(--text-xl);
}
.subtitle {
  margin: 2px 0 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.view-as {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.view-btn {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.view-btn.is-active {
  border-color: var(--accent);
  color: var(--ink-primary);
}
.finalist-banner {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3);
  border: 1px solid var(--accent);
  border-radius: var(--radius-md, 8px);
  background: var(--ground-canvas);
  font-size: var(--text-sm);
}
.banner-link {
  color: var(--accent);
  text-decoration: none;
  font-weight: 600;
}
.tabs {
  display: flex;
  gap: var(--space-2);
  border-bottom: 1px solid var(--line);
  padding-bottom: var(--space-2);
}
.tab-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid transparent;
  border-radius: var(--radius-sm, 6px);
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-sm);
}
.tab-btn.is-active {
  background: var(--ground-canvas);
  border-color: var(--line);
  color: var(--ink-primary);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
</style>
