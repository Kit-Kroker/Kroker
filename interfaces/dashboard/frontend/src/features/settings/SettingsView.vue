<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useUiStore } from '../../app/ui.store'
import SettingsBrainSpaces from './SettingsBrainSpaces.vue'
import SettingsConnectedResources from './SettingsConnectedResources.vue'
import SettingsDeciders from './SettingsDeciders.vue'
import SettingsIntegrations from './SettingsIntegrations.vue'
import SettingsMembers from './SettingsMembers.vue'
import SettingsModelsKeys from './SettingsModelsKeys.vue'
import SettingsMyAgents from './SettingsMyAgents.vue'
import SettingsOrganization from './SettingsOrganization.vue'
import SettingsPeople from './SettingsPeople.vue'
import SettingsQuotas from './SettingsQuotas.vue'
import SettingsToolAccess from './SettingsToolAccess.vue'
import SettingsWhereDataLives from './SettingsWhereDataLives.vue'

type SectionId =
  | 'members'
  | 'deciders'
  | 'quotas'
  | 'connected-resources'
  | 'tool-access'
  | 'people'
  | 'integrations'
  | 'models-keys'
  | 'data'
  | 'organization'
  | 'preferences'
  | 'my-agents'

interface NavGroup {
  testid: string
  label: string
  items: [SectionId, string][]
}

const auth = useAuthStore()
const caps = useCapabilitiesStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const activeSection = computed<SectionId>(() => {
  const s = route.params.section
  // Brain spaces is the second matrix of Agent access (v14 §13.1).
  if (s === 'brain-spaces') return 'tool-access'
  // Budgets close the Models page.
  if (s === 'budgets') return 'models-keys'
  if (
    s === 'members' ||
    s === 'deciders' ||
    s === 'quotas' ||
    s === 'connected-resources' ||
    s === 'tool-access' ||
    s === 'people' ||
    s === 'integrations' ||
    s === 'models-keys' ||
    s === 'data' ||
    s === 'organization' ||
    s === 'preferences' ||
    s === 'my-agents'
  ) {
    return s
  }
  return 'members'
})

const activeProjectId = computed(
  () => auth.selectedProjectId ?? auth.projects[0]?.project.id ?? null,
)

const projectName = computed(
  () => auth.projects.find((p) => p.project.id === activeProjectId.value)?.project.name ?? '',
)

const navGroups = computed<NavGroup[]>(() => [
  {
    testid: 'nav-group-project',
    label: projectName.value ? `Project · ${projectName.value}` : 'Project',
    items: [
      ['members', 'Members and roles'],
      ['deciders', 'Who decides'],
      ['connected-resources', 'Connected resources'],
      ['tool-access', 'Agent access'],
      ['quotas', 'Quotas'],
    ],
  },
  {
    testid: 'instance-settings-group',
    label: caps.instanceSettingsLabel,
    items: [
      ['people', 'People'],
      ['integrations', 'Integrations'],
      ['models-keys', 'Models and keys'],
      ['data', 'Where data lives'],
      ['organization', 'Organization'],
    ],
  },
  {
    testid: 'nav-group-you',
    label: 'You',
    items: [
      ['my-agents', 'My agents (MCP)'],
      ['preferences', 'Preferences'],
    ],
  },
])

const SUBTITLES: Partial<Record<SectionId, string>> = {
  members:
    'People from any department work in a project. Their role here sets which questions and gates reach them.',
  deciders: 'Each decision in this project goes to a role, not to whoever happens to be watching.',
  'connected-resources':
    'What this project uses from the connected integrations. A repository is a resource of a project, not the project.',
  'tool-access': 'What each agent role may do with each tool in this project.',
  quotas:
    'Limits per agent session, per experiment, per swarm and per day. The agent gateway enforces them.',
  people: 'Everyone with access to Kroker and the projects they work in.',
  integrations: 'Everything Kroker talks to, grouped by where it sits in the factory loop.',
  'models-keys': 'Where the factory gets its models, which role uses which, and what it may spend.',
  data: 'Which plane holds each kind of data, and whether the data plane is reachable.',
  organization: 'The edition and licence of this install.',
  'my-agents': 'Drive Kroker from the coding agent you already use.',
  preferences: 'Saved for your account.',
}

// The project pages name their project (v14 §13.1).
const PROJECT_TITLES: Partial<Record<SectionId, string>> = {
  members: 'members and roles',
  deciders: 'who decides',
  'connected-resources': 'connected resources',
  'tool-access': 'agent access',
  quotas: 'quotas',
}

const title = computed(() => {
  const own = PROJECT_TITLES[activeSection.value]
  const label =
    navGroups.value.flatMap((g) => g.items).find(([id]) => id === activeSection.value)?.[1] ?? ''
  return own && projectName.value ? `${projectName.value} · ${own}` : label
})

const people = ref<components['schemas']['Person'][]>([])
const planeHealth = ref<components['schemas']['PlaneHealth'] | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

function selectSection(section: SectionId): void {
  void router.push(`/settings/${section}`)
}

async function loadSection(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    if (activeSection.value === 'people') {
      const { data, response } = await controlPlane.GET('/people')
      if (response.ok && data) people.value = data.items
      else error.value = 'Failed to load directory'
    } else if (activeSection.value === 'data') {
      const { data, response } = await controlPlane.GET('/health/planes')
      if (response.ok && data) planeHealth.value = data
      else error.value = 'Failed to load plane health'
    }
  } finally {
    loading.value = false
  }
}

async function setTheme(theme: 'dark' | 'light'): Promise<void> {
  const ok = await auth.updatePreferences({ theme })
  ui.toast(
    ok ? `Theme switched to ${theme} · saved for your account` : 'Could not save theme',
    ok ? 'done' : 'failed',
  )
}

watch([activeSection, activeProjectId], () => {
  void loadSection()
})

onMounted(() => {
  if (!caps.loaded) void caps.load()
  void loadSection()
})
</script>

<template>
  <div class="settings-view" data-testid="settings-view">
    <nav class="settings-nav" aria-label="Settings">
      <template v-for="group in navGroups" :key="group.testid">
        <div class="group-title" :data-testid="group.testid">{{ group.label }}</div>
        <button
          v-for="[id, label] in group.items"
          :key="id"
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === id }"
          :aria-current="activeSection === id ? 'page' : undefined"
          :data-testid="`nav-${id}`"
          @click="selectSection(id)"
        >
          {{ label }}
        </button>
      </template>
    </nav>

    <section class="settings-body">
      <h1 class="page-title" data-testid="settings-title">{{ title }}</h1>
      <p class="page-sub" data-testid="settings-sub">{{ SUBTITLES[activeSection] }}</p>

      <SettingsMembers
        v-if="activeSection === 'members'"
        :project-id="activeProjectId"
        :project-name="projectName"
      />

      <SettingsDeciders v-else-if="activeSection === 'deciders'" :project-id="activeProjectId" />

      <SettingsQuotas v-else-if="activeSection === 'quotas'" :project-id="activeProjectId" />

      <SettingsConnectedResources
        v-else-if="activeSection === 'connected-resources'"
        :project-id="activeProjectId"
      />

      <template v-else-if="activeSection === 'tool-access'">
        <SettingsToolAccess :project-id="activeProjectId" />
        <SettingsBrainSpaces :project-id="activeProjectId" />
      </template>

      <SettingsPeople
        v-else-if="activeSection === 'people'"
        :people="people"
        :loading="loading"
        :error="error"
      />

      <SettingsIntegrations
        v-else-if="activeSection === 'integrations'"
        :can-manage="auth.canJudge && auth.isCompanyOwner"
      />

      <SettingsModelsKeys
        v-else-if="activeSection === 'models-keys'"
        :can-manage="auth.canJudge && auth.isCompanyOwner"
        :project-id="activeProjectId"
        :project-name="projectName"
      />

      <SettingsWhereDataLives
        v-else-if="activeSection === 'data'"
        :health="planeHealth"
        :loading="loading"
        :error="error"
      />

      <SettingsOrganization v-else-if="activeSection === 'organization'" />

      <template v-else-if="activeSection === 'preferences'">
        <div class="theme-row">
          <button
            type="button"
            class="theme-btn"
            :class="{ 'is-active': auth.preferences?.theme === 'dark' }"
            data-testid="pref-dark"
            @click="setTheme('dark')"
          >
            Dark
          </button>
          <button
            type="button"
            class="theme-btn"
            :class="{ 'is-active': auth.preferences?.theme === 'light' }"
            data-testid="pref-light"
            @click="setTheme('light')"
          >
            Light
          </button>
        </div>
      </template>

      <SettingsMyAgents v-else-if="activeSection === 'my-agents'" />
    </section>
  </div>
</template>

<style scoped>
.settings-view {
  height: 100%;
  display: grid;
  grid-template-columns: 236px minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.settings-nav {
  box-sizing: border-box;
  padding: 28px 12px;
  border-right: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow: auto;
}

.group-title {
  padding: 14px 10px 6px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.nav-btn,
.theme-btn {
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-md);
  text-align: left;
  cursor: pointer;
}

.nav-btn {
  width: 100%;
}

.nav-btn.is-active,
.theme-btn.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.settings-body {
  min-width: 0;
  overflow: auto;
  padding: 28px 40px 56px;
}

.page-title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}

.page-sub {
  margin: 6px 0 22px;
  max-width: 900px;
  font-size: var(--text-13-5);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.theme-row {
  display: flex;
  gap: var(--space-2);
}
</style>
