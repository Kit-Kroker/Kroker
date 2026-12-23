<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useUiStore } from '../../app/ui.store'
import SettingsBrainSpaces from './SettingsBrainSpaces.vue'
import SettingsBudgets from './SettingsBudgets.vue'
import SettingsConnectedResources from './SettingsConnectedResources.vue'
import SettingsDeciders from './SettingsDeciders.vue'
import SettingsIntegrations from './SettingsIntegrations.vue'
import SettingsMembers from './SettingsMembers.vue'
import SettingsModelsKeys from './SettingsModelsKeys.vue'
import SettingsMyAgents from './SettingsMyAgents.vue'
import SettingsPeople from './SettingsPeople.vue'
import SettingsQuotas from './SettingsQuotas.vue'
import SettingsToolAccess from './SettingsToolAccess.vue'
import SettingsWhereDataLives from './SettingsWhereDataLives.vue'

type SectionId =
  | 'members'
  | 'deciders'
  | 'quotas'
  | 'brain-spaces'
  | 'connected-resources'
  | 'tool-access'
  | 'people'
  | 'integrations'
  | 'models-keys'
  | 'budgets'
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
  if (
    s === 'members' ||
    s === 'deciders' ||
    s === 'quotas' ||
    s === 'brain-spaces' ||
    s === 'connected-resources' ||
    s === 'tool-access' ||
    s === 'people' ||
    s === 'integrations' ||
    s === 'models-keys' ||
    s === 'budgets' ||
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
      ['brain-spaces', 'Brain spaces'],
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
      ['budgets', 'Budgets'],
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
  'brain-spaces': 'What each agent role may do in each Brain space of this project.',
  quotas:
    'Limits per agent session, per experiment, per swarm and per day. The agent gateway enforces them.',
  people: 'Everyone with access to Kroker and the projects they work in.',
  integrations: 'Everything Kroker talks to, grouped by where it sits in the factory loop.',
  'models-keys': 'Where the factory gets its models and which role uses which.',
  budgets: 'What the company and each project may spend.',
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
  'brain-spaces': 'brain spaces',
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
const pats = ref<components['schemas']['Pat'][]>([])
const createdSecret = ref<string | null>(null)
const licenseText = ref('')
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
    } else if (activeSection.value === 'my-agents') {
      const { data, response } = await controlPlane.GET('/me/pats')
      if (response.ok && data) pats.value = data.items
      else error.value = 'Failed to load tokens'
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

async function createPat(payload: {
  name: string
  project_scope: string[]
  expires_at: string
  decision_scope: boolean
}): Promise<void> {
  const key = `pat_${Date.now()}`
  const { data, response } = await controlPlane.POST('/me/pats', {
    params: { header: { 'Idempotency-Key': key } },
    body: payload,
  })
  if (response.ok && data) {
    createdSecret.value = data.secret
    ui.toast(`Token "${data.name}" created · secret shown once`, 'done')
    await loadSection()
  } else {
    ui.toast('Could not create token', 'failed')
  }
}

async function revokePat(patId: string): Promise<void> {
  const { response } = await controlPlane.DELETE('/me/pats/{pat_id}', {
    params: { path: { pat_id: patId } },
  })
  if (response.ok) {
    pats.value = pats.value.filter((p) => p.id !== patId)
    ui.toast('Token revoked · immediate effect', 'done')
  } else {
    ui.toast('Could not revoke token', 'failed')
  }
}

async function submitLicense(): Promise<void> {
  if (!licenseText.value.trim()) return
  const licence = await caps.uploadLicense(licenseText.value.trim())
  if (licence) {
    licenseText.value = ''
    ui.toast('Licence activated · capabilities updated', 'done')
  } else {
    ui.toast(caps.error ?? 'Invalid licence key', 'failed')
  }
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

      <SettingsQuotas
        v-else-if="activeSection === 'quotas'"
        :project-id="activeProjectId"
        :can-edit="auth.canJudge && auth.canStartWork"
      />

      <SettingsBrainSpaces
        v-else-if="activeSection === 'brain-spaces'"
        :project-id="activeProjectId"
        :can-edit="auth.canJudge && auth.canStartWork"
      />

      <SettingsConnectedResources
        v-else-if="activeSection === 'connected-resources'"
        :project-id="activeProjectId"
      />

      <SettingsToolAccess
        v-else-if="activeSection === 'tool-access'"
        :project-id="activeProjectId"
        :can-edit="auth.canJudge && auth.canStartWork"
      />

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
      />

      <SettingsBudgets
        v-else-if="activeSection === 'budgets'"
        :can-manage="auth.canJudge && auth.isCompanyOwner"
      />

      <SettingsWhereDataLives
        v-else-if="activeSection === 'data'"
        :health="planeHealth"
        :loading="loading"
        :error="error"
      />

      <template v-else-if="activeSection === 'organization'">
        <p class="muted">
          Current edition: <strong data-testid="edition-label">{{ caps.edition }}</strong>
        </p>
        <p class="muted">
          Enterprise adds SAML SSO, SCIM provisioning, custom roles, SLA escalation chains,
          immutable SIEM audit export, and team budgets.
        </p>
        <div
          v-if="auth.canJudge && auth.isCompanyOwner"
          class="license-box"
          data-testid="license-upload-box"
        >
          <textarea
            v-model="licenseText"
            rows="3"
            placeholder="Paste signed licence key"
            data-testid="license-input"
          />
          <button
            type="button"
            class="btn-primary"
            data-testid="license-submit"
            @click="submitLicense"
          >
            Activate licence
          </button>
        </div>
      </template>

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

      <SettingsMyAgents
        v-else-if="activeSection === 'my-agents'"
        :pats="pats"
        :projects="auth.projects"
        :loading="loading"
        :error="error"
        :created-secret="createdSecret"
        @create="createPat"
        @revoke="revokePat"
      />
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

.muted {
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.license-box {
  margin-top: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  max-width: 460px;
}

.license-box textarea {
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.btn-primary {
  align-self: flex-start;
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  cursor: pointer;
}

.theme-row {
  display: flex;
  gap: var(--space-2);
}
</style>
