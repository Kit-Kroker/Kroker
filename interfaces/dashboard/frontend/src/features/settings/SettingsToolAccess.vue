<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { accessRoles, accessTools, canManageProject, kindName, nextLevel } from './settings.adapter'

type Grant = components['schemas']['AccessGrant']

const NOTE =
  'Stripe allows test mode only: live keys stay in the hosting secret store. Every agent gets a short-lived, per-run token for exactly what is granted here.'

const props = defineProps<{ projectId: string | null }>()

const auth = useAuthStore()
const ui = useUiStore()

const grants = ref<Grant[] | null>(null)
const etag = ref('')
const failed = ref(false)
const writing = ref(false)
let round = 0

const canManage = computed(
  () =>
    auth.canJudge &&
    canManageProject(auth.projects.find((p) => p.project.id === props.projectId)?.role),
)
const note = computed(() => (canManage.value ? `Click a cell to change it. ${NOTE}` : NOTE))

const tools = computed(() => accessTools(grants.value ?? []))
const rows = computed(() =>
  accessRoles(grants.value ?? []).map((role) => ({
    role,
    cells: tools.value.map((tool) => {
      const level =
        grants.value?.find((g) => g.agent_role === role && g.tool === tool)?.level ?? 'none'
      return { tool, level, label: `${role} · ${kindName(tool)}: ${level}` }
    }),
  })),
)

async function load(): Promise<void> {
  const mine = ++round
  failed.value = false
  if (!props.projectId) return
  let body: components['schemas']['AgentAccess'] | null = null
  try {
    const { data, response } = await controlPlane.GET('/projects/{project_id}/agent-access', {
      params: { path: { project_id: props.projectId } },
    })
    if (response.ok && data) body = data
  } catch {
    body = null
  }
  if (mine !== round) return
  grants.value = body?.items ?? null
  etag.value = body?.etag ?? ''
  failed.value = !body
}

// The put replaces the project's whole matrix.
async function cycle(role: string, tool: string, level: Grant['level']): Promise<void> {
  const projectId = props.projectId
  const held = grants.value
  if (!projectId || !held || writing.value || !canManage.value) return
  const grant = { agent_role: role, tool, level: nextLevel(tool, level) }
  const at = held.findIndex((g) => g.agent_role === role && g.tool === tool)
  const next = at < 0 ? [...held, grant] : held.map((g, i) => (i === at ? grant : g))
  const mine = round
  writing.value = true
  try {
    const { data, response, error } = await controlPlane.PUT(
      '/projects/{project_id}/agent-access',
      {
        params: { path: { project_id: projectId }, header: { 'If-Match': etag.value } },
        body: { items: next },
      },
    )
    if (response.ok && data) {
      ui.toast('Agent access updated', 'done')
      if (mine !== round) return
      grants.value = data.items
      etag.value = data.etag
    } else if (response.status === 412) {
      ui.toast('Changed elsewhere. Reloaded.', 'failed')
      if (mine === round) await load()
    } else {
      const detail = (error as { detail?: string } | undefined)?.detail
      ui.toast(detail || 'Could not change the access', 'failed')
    }
  } catch {
    ui.toast('Could not change the access', 'failed')
  } finally {
    writing.value = false
  }
}

watch(
  () => props.projectId,
  () => {
    grants.value = null
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="access" data-testid="settings-tool-access">
    <p v-if="!projectId" class="s-note">Select a project to manage agent access.</p>
    <StateNote kind="error" v-else-if="failed" data-testid="access-error">
      The agent access matrix could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!grants">Loading agent access…</StateNote>
    <template v-else>
      <StateNote kind="empty" v-if="rows.length === 0" data-testid="access-empty"
        >No grants yet.</StateNote
      >
      <template v-else>
        <div class="m-row m-head" :style="{ '--cols': tools.length }" data-testid="access-head">
          <span>Agent role</span>
          <span v-for="tool in tools" :key="tool" class="tool">{{ kindName(tool) }}</span>
        </div>
        <div class="m-list" :style="{ '--cols': tools.length }">
          <div
            v-for="row in rows"
            :key="row.role"
            class="m-row"
            :data-testid="`access-row-${row.role}`"
          >
            <span class="m-role">{{ row.role }}</span>
            <button
              v-for="cell in row.cells"
              :key="cell.tool"
              type="button"
              class="m-cell"
              :data-level="cell.level"
              :aria-label="cell.label"
              :disabled="!canManage || writing"
              :data-testid="`access-${row.role}-${cell.tool}`"
              @click="cycle(row.role, cell.tool, cell.level)"
            >
              {{ cell.level === 'none' ? '—' : cell.level }}
            </button>
          </div>
        </div>
        <p class="s-note note" data-testid="access-note">{{ note }}</p>
      </template>
    </template>
  </div>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.access {
  max-width: 1000px;
  display: flex;
  flex-direction: column;
}

.tool {
  min-width: 0;
  text-align: center;
  overflow-wrap: anywhere;
}

.note {
  margin-top: 14px;
}

.m-cell[data-level='read'] {
  border-color: var(--line-strong);
  color: var(--ink-secondary);
}

.m-cell[data-level='comment'] {
  border-color: var(--line-strong);
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.m-cell[data-level='write'] {
  border-color: var(--status-waiting);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
}

.m-cell[data-level='test'] {
  border-color: var(--status-running);
  color: var(--status-running);
}
</style>
