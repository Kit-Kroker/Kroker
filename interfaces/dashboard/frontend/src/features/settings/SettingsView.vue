<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PrincipalAvatar } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useUiStore } from '../../app/ui.store'
import { resolveOpenEnum } from '../../shared/openEnum'
import SettingsBrainSpaces from './SettingsBrainSpaces.vue'
import SettingsBudgets from './SettingsBudgets.vue'
import SettingsConnectedResources from './SettingsConnectedResources.vue'
import SettingsIntegrations from './SettingsIntegrations.vue'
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

const ROLE_LABELS = {
  owner: 'Owner',
  tech_lead: 'Tech lead',
  product_owner: 'Product owner',
  developer: 'Developer',
  designer: 'Designer',
  qa: 'QA',
  viewer: 'Viewer',
} as const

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

const members = ref<components['schemas']['Member'][]>([])
const deciders = ref<components['schemas']['Deciders'] | null>(null)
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
    if (activeSection.value === 'members' && activeProjectId.value) {
      const { data, response } = await controlPlane.GET('/projects/{project_id}/members', {
        params: { path: { project_id: activeProjectId.value } },
      })
      if (response.ok && data) members.value = data.items
      else error.value = 'Failed to load members'
    } else if (activeSection.value === 'deciders' && activeProjectId.value) {
      const { data, response } = await controlPlane.GET('/projects/{project_id}/deciders', {
        params: { path: { project_id: activeProjectId.value } },
      })
      if (response.ok && data) deciders.value = data
      else error.value = 'Failed to load deciders'
    } else if (activeSection.value === 'people') {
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
    <nav class="settings-nav" aria-label="Settings sections">
      <div class="nav-group">
        <div class="group-title">Project</div>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'members' }"
          data-testid="nav-members"
          @click="selectSection('members')"
        >
          Members &amp; roles
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'deciders' }"
          data-testid="nav-deciders"
          @click="selectSection('deciders')"
        >
          Who decides
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'quotas' }"
          data-testid="nav-quotas"
          @click="selectSection('quotas')"
        >
          Quotas
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'brain-spaces' }"
          data-testid="nav-brain-spaces"
          @click="selectSection('brain-spaces')"
        >
          Agent access · Brain spaces
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'connected-resources' }"
          data-testid="nav-connected-resources"
          @click="selectSection('connected-resources')"
        >
          Connected resources
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'tool-access' }"
          data-testid="nav-tool-access"
          @click="selectSection('tool-access')"
        >
          Tool access &amp; routing
        </button>
      </div>

      <div class="nav-group">
        <div class="group-title" data-testid="instance-settings-group">
          {{ caps.instanceSettingsLabel }}
        </div>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'people' }"
          data-testid="nav-people"
          @click="selectSection('people')"
        >
          People
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'integrations' }"
          data-testid="nav-integrations"
          @click="selectSection('integrations')"
        >
          Integrations
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'models-keys' }"
          data-testid="nav-models-keys"
          @click="selectSection('models-keys')"
        >
          Models &amp; keys
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'budgets' }"
          data-testid="nav-budgets"
          @click="selectSection('budgets')"
        >
          Budgets
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'data' }"
          data-testid="nav-data"
          @click="selectSection('data')"
        >
          Where data lives
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'organization' }"
          data-testid="nav-organization"
          @click="selectSection('organization')"
        >
          Organization
        </button>
      </div>

      <div class="nav-group">
        <div class="group-title">You</div>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'preferences' }"
          data-testid="nav-preferences"
          @click="selectSection('preferences')"
        >
          Preferences
        </button>
        <button
          type="button"
          class="nav-btn"
          :class="{ 'is-active': activeSection === 'my-agents' }"
          data-testid="nav-my-agents"
          @click="selectSection('my-agents')"
        >
          My agents
        </button>
      </div>
    </nav>

    <section class="settings-body">
      <template v-if="activeSection === 'members'">
        <h2 class="section-title">Members &amp; roles</h2>
        <p v-if="!activeProjectId" class="muted">Select a project to view members.</p>
        <p v-else-if="loading" class="muted">Loading members…</p>
        <ul v-else class="list">
          <li v-for="m in members" :key="m.id" class="row" data-testid="member-row">
            <PrincipalAvatar kind="person" :name="m.person.display_name ?? m.person.id" />
            <span class="role-chip">{{ resolveOpenEnum(m.role, ROLE_LABELS).label }}</span>
          </li>
        </ul>
      </template>

      <template v-else-if="activeSection === 'deciders'">
        <h2 class="section-title">Who decides</h2>
        <p v-if="!activeProjectId" class="muted">Select a project to view decision routing.</p>
        <table v-else-if="deciders" class="table">
          <thead>
            <tr>
              <th>Decision kind</th>
              <th>Role</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in deciders.mappings" :key="row.decision_kind">
              <td class="mono">{{ row.decision_kind }}</td>
              <td>{{ resolveOpenEnum(row.role, ROLE_LABELS).label }}</td>
            </tr>
          </tbody>
        </table>
      </template>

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
        :can-edit="auth.canJudge && auth.canStartWork"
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
        <h2 class="section-title">Organization</h2>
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
        <h2 class="section-title">Preferences</h2>
        <div class="theme-row">
          <button
            type="button"
            class="nav-btn"
            :class="{ 'is-active': auth.preferences?.theme === 'dark' }"
            data-testid="pref-dark"
            @click="setTheme('dark')"
          >
            Dark
          </button>
          <button
            type="button"
            class="nav-btn"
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
  grid-template-columns: 220px minmax(0, 1fr);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.settings-nav {
  padding: var(--space-4);
  border-right: 1px solid var(--line);
  background: var(--ground-canvas);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.nav-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.group-title {
  padding: 0 8px 4px;
  font-size: var(--text-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
}

.nav-btn {
  padding: 6px 8px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  text-align: left;
  cursor: pointer;
}

.nav-btn.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-weight: 500;
}

.settings-body {
  padding: var(--space-5);
  overflow-y: auto;
}

.section-title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.role-chip,
.mono {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.muted {
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.table th,
.table td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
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
