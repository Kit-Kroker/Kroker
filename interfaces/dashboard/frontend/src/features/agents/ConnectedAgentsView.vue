<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { PrincipalAvatar, QuotaBar } from '@kroker/ui'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { resolveOpenEnum } from '../../shared/openEnum'

type AgentConnection = components['schemas']['AgentConnection']
type AgentRole = AgentConnection['role']
type AgentClient = AgentConnection['client']
type QuotaUsageItem = DataPlaneComponents['schemas']['QuotaUsageItem']

const CLIENT_LABELS: Record<AgentClient, string> = {
  claude_code: 'Claude Code',
  codex_cli: 'Codex CLI',
  cursor: 'Cursor',
  mcp_client: 'Any MCP client',
}

const STATE_LABELS: Record<AgentConnection['state'], string> = {
  live: 'live',
  waiting_for_first_call: 'waiting for the first call',
  ended: 'ended',
  revoked: 'revoked',
}

const ROLE_TOOLS: Record<AgentRole, string[]> = {
  researcher: [
    'board.read',
    'brain.read',
    'brain.write (How-tos, Hypotheses, Discussions)',
    'board.claim',
    'board.release',
    'board.evidence',
    'lab.propose',
    'lab.submit',
    'sandbox.run',
    'archive.read',
  ],
  builder: [
    'board.read',
    'brain.read',
    'brain.write (How-tos, Discussions)',
    'board.claim',
    'board.release',
    'board.evidence',
    'repo.write (own branch)',
    'tests.run',
    'sandbox.run',
  ],
  reviewer: [
    'board.read',
    'brain.read',
    'brain.write (Discussions)',
    'board.claim (review tasks)',
    'board.release',
    'review.comment',
    'lab.compare (not own)',
  ],
  auditor: [
    'board.read',
    'brain.read',
    'brain.write (Discussions)',
    'metrics.read',
    'activity.read',
    'lab.flag (proposal only)',
  ],
  coordinator: [
    'board.read',
    'brain.read',
    'brain.write (Digests)',
    'board.create_task',
    'archive.read',
  ],
}

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const connections = ref<AgentConnection[]>([])
const usageItems = ref<QuotaUsageItem[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const revokingId = ref<string | null>(null)

const clientChoice = ref<AgentClient>('claude_code')
const projectChoice = ref('')
const behalfChoice = ref<'me' | 'project'>('me')
const roleChoice = ref<AgentRole>('builder')
const modelFamily = ref('claude')
const creating = ref(false)
const createError = ref<string | null>(null)
const createdCommand = ref<string | null>(null)
const createdRole = ref<AgentRole | null>(null)

const activeProjectId = computed(
  () => auth.selectedProjectId ?? auth.projects[0]?.project.id ?? null,
)

const canManage = computed(() => auth.canJudge && auth.canStartWork)

const visibleConnections = computed(() => {
  if (!auth.selectedProjectId) return connections.value
  return connections.value.filter((c) => c.project.id === auth.selectedProjectId)
})

const selectedRoleTools = computed(() => ROLE_TOOLS[roleChoice.value] ?? [])

function syncProjectChoice(): void {
  const next = activeProjectId.value ?? ''
  if (next && !projectChoice.value) projectChoice.value = next
  else if (auth.selectedProjectId) projectChoice.value = auth.selectedProjectId
}

function nextIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

function sessionUsageFor(sessionId: string): QuotaUsageItem[] {
  return usageItems.value.filter((item) => item.scope === 'session' && item.scope_id === sessionId)
}

function clientLabel(client: AgentClient): string {
  return resolveOpenEnum(client, CLIENT_LABELS).label
}

function stateLabel(state: AgentConnection['state']): string {
  return STATE_LABELS[state] ?? state
}

async function loadConnections(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const res = await controlPlane.GET('/agent-connections')
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load connected agents'
      connections.value = []
    } else {
      connections.value = res.data.items
    }

    if (activeProjectId.value) {
      await auth.ensureGatewayToken()
      const usageRes = await dataPlane.GET('/quotas/usage', {
        params: { query: { project: activeProjectId.value } },
      })
      if (usageRes.response.ok && usageRes.data) {
        usageItems.value = usageRes.data.items
      } else {
        usageItems.value = []
      }
    }
  } finally {
    loading.value = false
  }
}

async function revokeSession(sessionId: string): Promise<void> {
  if (!canManage.value) return
  revokingId.value = sessionId
  try {
    const res = await controlPlane.DELETE('/agent-connections/{session_id}', {
      params: { path: { session_id: sessionId } },
    })
    if (res.response.ok && res.data) {
      connections.value = connections.value.map((item) =>
        item.id === sessionId ? res.data! : item,
      )
      ui.toast('Session revoked · claims returned to Open', 'done')
      await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
    } else {
      ui.toast(res.error?.detail ?? 'Could not revoke session', 'failed')
    }
  } finally {
    revokingId.value = null
  }
}

async function createConnection(): Promise<void> {
  if (!canManage.value) return
  const targetProject = auth.projects.find((p) => p.project.id === projectChoice.value)
  if (!targetProject) {
    createError.value = 'Select a project.'
    return
  }
  const onBehalfOf =
    behalfChoice.value === 'me'
      ? (auth.principal?.id ?? targetProject.project.id)
      : targetProject.project.id
  const family = modelFamily.value.trim() || 'claude'

  creating.value = true
  createError.value = null
  try {
    const res = await controlPlane.POST('/agent-connections', {
      params: { header: { 'Idempotency-Key': nextIdempotencyKey('conn') } },
      body: {
        client: clientChoice.value,
        on_behalf_of: onBehalfOf,
        role: roleChoice.value,
        project: {
          id: targetProject.project.id,
          name: targetProject.project.name,
        },
        model_family: family,
      },
    })
    if (res.response.ok && res.data) {
      connections.value = [res.data.session, ...connections.value]
      createdCommand.value = res.data.command
      createdRole.value = res.data.session.role
      ui.toast(`Connected · role ${res.data.session.role} locked`, 'done')
      await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
    } else {
      createError.value =
        res.error?.detail ?? res.error?.title ?? 'Could not create agent connection.'
    }
  } finally {
    creating.value = false
  }
}

async function copyCommand(): Promise<void> {
  if (!createdCommand.value) return
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(createdCommand.value)
    ui.toast('Command copied to clipboard', 'done')
  }
}

watch(activeProjectId, () => {
  syncProjectChoice()
  void loadConnections()
})

onMounted(() => {
  syncProjectChoice()
  void loadConnections()
})
</script>

<template>
  <div class="agents-page" data-testid="connected-agents-view">
    <header class="page-header">
      <div>
        <h1 class="page-title">Factory · Connected agents</h1>
        <p class="page-subtitle">
          Every internal and external session acts through the agent gateway with a locked role and
          scoped quotas.
        </p>
      </div>
    </header>

    <div class="agents-layout">
      <section class="sessions-panel" aria-label="Agent sessions">
        <div class="panel-head">
          <h2 class="section-title">Sessions</h2>
          <span class="count-chip">{{ visibleConnections.length }}</span>
        </div>

        <p v-if="loading" class="muted" data-testid="agents-loading">Loading agent sessions…</p>
        <p v-else-if="error" class="err" data-testid="agents-error">{{ error }}</p>
        <p v-else-if="visibleConnections.length === 0" class="muted" data-testid="agents-empty">
          No agent sessions connected yet.
        </p>

        <ul v-else class="session-list">
          <li
            v-for="session in visibleConnections"
            :key="session.id"
            class="session-card"
            :class="{ 'is-revoked': session.state === 'revoked' }"
            :data-testid="`agent-session-${session.id}`"
          >
            <div class="session-top">
              <div class="session-identity">
                <PrincipalAvatar
                  kind="agent"
                  :name="session.avatar ?? session.id"
                  :id="session.id"
                  :on-behalf-of="session.on_behalf_of"
                />
                <span class="badge">{{ clientLabel(session.client) }}</span>
                <span class="badge">{{ session.internal ? 'Internal' : 'External' }}</span>
                <span class="state-badge" :class="`state-${session.state}`">
                  {{ stateLabel(session.state) }}
                </span>
              </div>

              <button
                v-if="canManage && session.state !== 'revoked' && session.state !== 'ended'"
                type="button"
                class="btn-revoke"
                :disabled="revokingId === session.id"
                :data-testid="`revoke-session-${session.id}`"
                @click="revokeSession(session.id)"
              >
                {{ revokingId === session.id ? 'Revoking…' : 'Revoke' }}
              </button>
            </div>

            <div class="session-meta">
              <span>on behalf of {{ session.on_behalf_of }}</span>
              <span>{{ session.project.name }}</span>
              <span>since {{ session.created_at }}</span>
            </div>

            <div class="session-role-row">
              <span class="role-lock">role {{ session.role }} · locked</span>
              <span class="family-note">
                {{ session.model_family }}
                <template v-if="!session.family_verified">(declared)</template>
              </span>
            </div>

            <div class="tools-row">
              <span v-for="tool in session.tools" :key="tool" class="tool-chip">{{ tool }}</span>
            </div>

            <div v-if="sessionUsageFor(session.id).length > 0" class="session-quotas">
              <QuotaBar
                v-for="item in sessionUsageFor(session.id)"
                :key="`${item.scope_id}-${item.counter}`"
                :label="item.counter"
                :used="item.used"
                :limit="item.limit ?? item.used"
              />
            </div>
          </li>
        </ul>
      </section>

      <aside
        v-if="canManage"
        class="connect-panel"
        aria-label="Connect your agent"
        data-testid="connect-agent-panel"
      >
        <h2 class="section-title">Connect your agent</h2>

        <form class="connect-form" @submit.prevent="createConnection">
          <label class="field">
            <span class="field-label">Client</span>
            <select v-model="clientChoice" class="input" data-testid="connect-client">
              <option value="claude_code">Claude Code</option>
              <option value="codex_cli">Codex CLI</option>
              <option value="cursor">Cursor</option>
              <option value="mcp_client">Any MCP client</option>
            </select>
          </label>

          <label class="field">
            <span class="field-label">Project</span>
            <select v-model="projectChoice" class="input" data-testid="connect-project">
              <option
                v-for="entry in auth.projects"
                :key="entry.project.id"
                :value="entry.project.id"
              >
                {{ entry.project.name }}
              </option>
            </select>
          </label>

          <label class="field">
            <span class="field-label">On behalf of</span>
            <select v-model="behalfChoice" class="input" data-testid="connect-behalf">
              <option value="me">
                Me ({{ auth.principal?.display_name ?? auth.principal?.id }})
              </option>
              <option value="project">Project</option>
            </select>
          </label>

          <label class="field">
            <span class="field-label">Role (locked)</span>
            <select v-model="roleChoice" class="input" data-testid="connect-role">
              <option value="researcher">researcher</option>
              <option value="builder">builder</option>
              <option value="reviewer">reviewer</option>
              <option value="auditor">auditor</option>
              <option value="coordinator">coordinator</option>
            </select>
          </label>

          <label class="field">
            <span class="field-label">Model family</span>
            <input
              v-model="modelFamily"
              type="text"
              class="input"
              data-testid="connect-family"
              placeholder="claude"
            />
          </label>

          <div class="role-tools-box" data-testid="connect-role-tools">
            <div class="field-label">Tools for {{ roleChoice }}</div>
            <ul class="tool-lines">
              <li v-for="tool in selectedRoleTools" :key="tool" class="mono">{{ tool }}</li>
            </ul>
            <p class="never-available" data-testid="never-available-line">
              Never available to agents: score · approve · verify · registry write · hidden set ·
              lab rules write
            </p>
          </div>

          <p v-if="createError" class="err" data-testid="connect-error">{{ createError }}</p>

          <button
            type="submit"
            class="btn-primary"
            :disabled="creating"
            data-testid="connect-submit"
          >
            {{ creating ? 'Creating connection…' : 'Create connection' }}
          </button>
        </form>

        <div v-if="createdCommand" class="command-banner" data-testid="created-command-banner">
          <div class="command-head">
            <strong>Paste command (shown once · role {{ createdRole }} locked)</strong>
            <button type="button" class="btn-ghost" @click="copyCommand">Copy</button>
          </div>
          <pre class="command-code">{{ createdCommand }}</pre>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.agents-page {
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
}

.page-title {
  margin: 0;
  font-size: var(--text-xl);
}

.page-subtitle {
  margin: var(--space-1) 0 0;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.agents-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: var(--space-4);
  align-items: start;
}

@media (max-width: 980px) {
  .agents-layout {
    grid-template-columns: 1fr;
  }
}

.sessions-panel,
.connect-panel {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.panel-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.section-title {
  margin: 0;
  font-size: var(--text-base);
}

.count-chip,
.badge,
.tool-chip,
.state-badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line);
  background: var(--ground-canvas);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.state-live {
  border-color: var(--status-done);
  color: var(--status-done);
}

.state-waiting_for_first_call {
  border-color: var(--status-waiting);
  color: var(--status-waiting);
}

.state-revoked {
  border-color: var(--status-failed);
  color: var(--status-failed);
}

.session-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.session-card {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.session-card.is-revoked {
  opacity: 0.55;
}

.session-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.session-identity {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.session-meta,
.session-role-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.role-lock {
  color: var(--ink-primary);
  font-weight: 500;
}

.tools-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.session-quotas {
  display: grid;
  gap: var(--space-2);
  padding-top: var(--space-1);
}

.connect-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.field-label {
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
  font-size: var(--text-sm);
}

.role-tools-box {
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-sm);
  padding: var(--space-2);
  background: var(--ground-canvas);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.tool-lines {
  list-style: none;
  margin: 0;
  padding: 0;
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.mono {
  font-family: var(--font-mono);
}

.never-available {
  margin: var(--space-1) 0 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.btn-primary {
  padding: 8px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
}

.btn-revoke,
.btn-ghost {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: transparent;
  font-size: var(--text-xs);
  cursor: pointer;
}

.btn-revoke {
  color: var(--status-failed);
}

.btn-ghost {
  color: var(--ink-primary);
}

.command-banner {
  border: 1px solid var(--status-done);
  border-radius: var(--radius-sm);
  background: var(--status-done-tint);
  padding: var(--space-2);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-xs);
}

.command-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.command-code {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
  font-family: var(--font-mono);
}

.muted {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.err {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
