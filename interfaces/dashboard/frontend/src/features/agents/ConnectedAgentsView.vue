<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { quotaRows, sessionView } from './connected.adapter'
import ConnectPanel from './ConnectPanel.vue'
import SessionRow from './SessionRow.vue'

type AgentConnection = components['schemas']['AgentConnection']
type QuotaUsageItem = DataPlane['schemas']['QuotaUsageItem']

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const connections = ref<AgentConnection[]>([])
const usage = ref<Record<string, QuotaUsageItem[] | 'unavailable'>>({})
const people = ref(new Map<string, string>())
const now = ref(new Date())
const loading = ref(false)
const error = ref<string | null>(null)
const revoking = ref(new Set<string>())
const connectOpen = ref(false)

const canManage = computed(() => auth.canJudge && auth.canStartWork)

const visible = computed(() =>
  auth.selectedProjectId
    ? connections.value.filter((c) => c.project.id === auth.selectedProjectId)
    : connections.value,
)

const names = computed(
  () =>
    new Map([
      ...people.value,
      ...auth.projects.map((p) => [p.project.id, p.project.name] as const),
    ]),
)

const rows = computed(() =>
  visible.value.map((session) => {
    const read = usage.value[session.project.id]
    return {
      view: sessionView(session, names.value, now.value),
      avatar: session.avatar ?? session.id,
      usage:
        read === undefined
          ? ('reading' as const)
          : read === 'unavailable'
            ? read
            : quotaRows(read, session.id),
    }
  }),
)

const connectProjects = computed(() =>
  auth.projects
    .filter((p) => p.role !== 'viewer')
    .map((p) => ({ id: p.project.id, name: p.project.name })),
)

const principal = computed(() => ({
  id: auth.principal?.id ?? '',
  name: auth.principal?.display_name ?? auth.principal?.id ?? '',
}))

// Each load is numbered, so a late answer for a previous project is dropped.
let latest = 0

async function load(): Promise<void> {
  const read = ++latest
  loading.value = true
  error.value = null
  usage.value = {}
  try {
    const res = await controlPlane.GET('/agent-connections')
    if (read !== latest) return
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load connected agents'
      connections.value = []
      return
    }
    now.value = new Date()
    connections.value = res.data.items
    void loadUsage(read)
  } catch {
    if (read !== latest) return
    error.value = 'Could not load connected agents'
    connections.value = []
  } finally {
    if (read === latest) loading.value = false
  }
}

async function readUsage(project: string): Promise<QuotaUsageItem[] | 'unavailable'> {
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/quotas/usage', { params: { query: { project } } })
    return res.response.ok && res.data ? res.data.items : 'unavailable'
  } catch {
    return 'unavailable'
  }
}

// Counters are read per project, so one read for each project on screen.
async function loadUsage(read: number): Promise<void> {
  const projects = [...new Set(visible.value.map((c) => c.project.id))]
  const answers = await Promise.all(projects.map(async (p) => [p, await readUsage(p)] as const))
  if (read === latest) usage.value = Object.fromEntries(answers)
}

// Without the directory the rows keep the ids.
async function loadPeople(): Promise<void> {
  try {
    const res = await controlPlane.GET('/people')
    if (res.data) people.value = new Map(res.data.items.map((p) => [p.id, p.display_name]))
  } catch {
    people.value = new Map()
  }
}

async function revoke(sessionId: string): Promise<void> {
  if (!canManage.value) return
  revoking.value.add(sessionId)
  try {
    const res = await controlPlane.DELETE('/agent-connections/{session_id}', {
      params: { path: { session_id: sessionId } },
    })
    if (!res.response.ok || !res.data) {
      ui.toast(res.error?.detail ?? 'Could not revoke session', 'failed')
      return
    }
    connections.value = connections.value.map((c) => (c.id === sessionId ? res.data! : c))
    ui.toast(
      `${sessionId} revoked · its claims return to the board; its Brain edits stay and can be reverted`,
      'done',
    )
    await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
  } catch {
    ui.toast('Could not revoke session', 'failed')
  } finally {
    revoking.value.delete(sessionId)
  }
}

async function added(session: AgentConnection): Promise<void> {
  now.value = new Date()
  connections.value = [session, ...connections.value]
  void loadUsage(latest)
  await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
}

watch(
  () => auth.selectedProjectId,
  () => void load(),
)

onMounted(() => {
  void load()
  void loadPeople()
})
</script>

<template>
  <div class="connected" data-testid="connected-agents-view">
    <div class="intro">
      <p class="explainer">
        Agent sessions are principals, like people. Each acts on behalf of a project or a named
        person, with one role locked for the whole session, its own quotas and only the tools that
        role grants. Every claim and every edit names the session that made it.
      </p>
      <button
        v-if="canManage"
        type="button"
        class="toggle"
        :aria-expanded="connectOpen"
        data-testid="connect-toggle"
        @click="connectOpen = !connectOpen"
      >
        Connect your agent
      </button>
    </div>

    <ConnectPanel
      v-if="canManage && connectOpen"
      :projects="connectProjects"
      :selected-project-id="auth.selectedProjectId"
      :principal="principal"
      @created="added"
    />

    <p v-if="loading && rows.length === 0" class="muted" data-testid="agents-loading">
      Loading agent sessions…
    </p>
    <p v-else-if="error" class="err" data-testid="agents-error">{{ error }}</p>
    <p v-else-if="rows.length === 0" class="muted" data-testid="agents-empty">
      No agent sessions connected yet.
    </p>
    <ul v-else class="list">
      <SessionRow
        v-for="row in rows"
        :key="row.view.id"
        :view="row.view"
        :avatar="row.avatar"
        :usage="row.usage"
        :can-manage="canManage"
        :busy="revoking.has(row.view.id)"
        @revoke="revoke(row.view.id)"
      />
    </ul>
  </div>
</template>

<style scoped>
.connected {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.intro {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  max-width: 1300px;
}

.explainer {
  max-width: 860px;
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.toggle {
  flex: none;
  padding: 7px 14px;
  border: none;
  border-radius: var(--radius-7);
  background: var(--ink-primary);
  color: var(--ground-canvas);
  font: inherit;
  font-size: var(--text-md);
  font-weight: 600;
  cursor: pointer;
}

.list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 1300px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.muted,
.err {
  margin: 0;
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.err {
  color: var(--status-failed);
}
</style>
