<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { RESOURCE_GROUPS, canManageProject, groupOf, kindName } from './settings.adapter'

type Binding = components['schemas']['Binding']
type Connection = components['schemas']['Connection']

const STATUS_WORDS: Record<string, string> = {
  connected: 'connected',
  needs_attention: 'needs attention',
  not_connected: 'not connected',
  unknown: 'status unknown',
}

const props = defineProps<{ projectId: string | null }>()

const auth = useAuthStore()
const ui = useUiStore()

const bindings = ref<Binding[] | null>(null)
const etag = ref('')
const connections = ref<Connection[]>([])
const failed = ref(false)
const writing = ref(false)
const openGroup = ref<string | null>(null)
const connectionId = ref('')
const resource = ref('')
let round = 0

const canManage = computed(
  () =>
    auth.canJudge &&
    canManageProject(auth.projects.find((p) => p.project.id === props.projectId)?.role),
)

async function readBindings(projectId: string) {
  try {
    const { data, response } = await controlPlane.GET('/projects/{project_id}/bindings', {
      params: { path: { project_id: projectId } },
    })
    return response.ok && data ? data : null
  } catch {
    return null
  }
}

async function readConnections(): Promise<Connection[]> {
  try {
    const { data, response } = await controlPlane.GET('/connections')
    return response.ok && data ? data.items : []
  } catch {
    // The rows keep their place; their status reads unknown.
    return []
  }
}

async function load(): Promise<void> {
  const mine = ++round
  failed.value = false
  if (!props.projectId) return
  const [bound, listed] = await Promise.all([readBindings(props.projectId), readConnections()])
  if (mine !== round) return
  bindings.value = bound?.items ?? null
  etag.value = bound?.etag ?? ''
  failed.value = !bound
  connections.value = listed
}

const groups = computed(() => {
  const rows = (bindings.value ?? []).map((binding, index) => ({
    binding,
    index,
    group: groupOf(binding.kind),
    status: connections.value.find((c) => c.id === binding.connection)?.status ?? 'unknown',
  }))
  const other = rows.some((r) => r.group === 'other')
    ? [{ id: 'other' as const, label: 'Other' }]
    : []
  return [...RESOURCE_GROUPS, ...other].map((g) => ({
    ...g,
    rows: rows.filter((r) => r.group === g.id),
    choices: connections.value.filter(
      (c) => c.status !== 'not_connected' && groupOf(c.kind) === g.id,
    ),
  }))
})

function closeForm(): void {
  openGroup.value = null
  connectionId.value = ''
  resource.value = ''
}

function openForm(group: string, choices: Connection[]): void {
  openGroup.value = group
  connectionId.value = choices[0]?.id ?? ''
  resource.value = ''
}

// The put replaces the project's whole set.
async function save(next: Binding[]): Promise<boolean> {
  const projectId = props.projectId
  if (!projectId || writing.value) return false
  const mine = round
  writing.value = true
  try {
    const { data, response, error } = await controlPlane.PUT('/projects/{project_id}/bindings', {
      params: { path: { project_id: projectId }, header: { 'If-Match': etag.value } },
      body: { items: next },
    })
    if (response.ok && data) {
      ui.toast('Connected resources updated', 'done')
      if (mine !== round) return false
      bindings.value = data.items
      etag.value = data.etag
      return true
    }
    if (response.status === 412) {
      ui.toast('Changed elsewhere. Reloaded.', 'failed')
      if (mine === round) await load()
    } else {
      const detail = (error as { detail?: string } | undefined)?.detail
      ui.toast(detail || 'Could not update the connected resources', 'failed')
    }
    return false
  } catch {
    ui.toast('Could not update the connected resources', 'failed')
    return false
  } finally {
    writing.value = false
  }
}

async function bind(): Promise<void> {
  const connection = connections.value.find((c) => c.id === connectionId.value)
  const name = resource.value.trim()
  if (!connection || !name || !bindings.value) return
  const saved = await save([
    ...bindings.value,
    { connection: connection.id, kind: connection.kind, resource: name },
  ])
  if (saved) closeForm()
}

async function unbind(index: number): Promise<void> {
  if (!bindings.value) return
  await save(bindings.value.filter((_, i) => i !== index))
}

watch(
  () => props.projectId,
  () => {
    bindings.value = null
    connections.value = []
    closeForm()
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="resources" data-testid="settings-connected-resources">
    <p v-if="!projectId" class="s-note">Select a project to manage connected resources.</p>
    <StateNote kind="error" v-else-if="failed" data-testid="resources-error">
      The connected resources could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!bindings">Loading connected resources…</StateNote>
    <div v-else class="grid">
      <section
        v-for="g in groups"
        :key="g.id"
        class="s-card group"
        :aria-label="g.label"
        :data-testid="`resources-group-${g.id}`"
      >
        <h2 class="label">{{ g.label }}</h2>
        <div
          v-for="row in g.rows"
          :key="row.index"
          class="resource"
          :data-testid="`resource-row-${row.binding.connection}`"
        >
          <span
            class="dot"
            :data-status="row.status"
            :title="STATUS_WORDS[row.status]"
            :data-testid="`resource-status-${row.binding.connection}`"
            ><span class="sr-only">{{ STATUS_WORDS[row.status] }}</span></span
          >
          <span class="kind">{{ kindName(row.binding.kind) }}</span>
          <span class="value" :title="row.binding.resource">{{ row.binding.resource }}</span>
          <button
            v-if="canManage"
            type="button"
            class="s-btn"
            :disabled="writing"
            :aria-label="`Unbind ${row.binding.resource}`"
            :data-testid="`unbind-${row.index}`"
            @click="unbind(row.index)"
          >
            Unbind
          </button>
        </div>
        <p v-if="g.rows.length === 0" class="s-note" data-testid="group-empty">Nothing bound</p>

        <template v-if="canManage && g.id !== 'other'">
          <div v-if="openGroup !== g.id">
            <button
              type="button"
              class="s-btn"
              :aria-label="`${g.rows.length ? 'Change' : 'Bind'}: ${g.label}`"
              :data-testid="`bind-open-${g.id}`"
              @click="openForm(g.id, g.choices)"
            >
              {{ g.rows.length ? 'Change' : 'Bind' }}
            </button>
          </div>
          <form
            v-else-if="g.choices.length"
            class="bind"
            :data-testid="`bind-form-${g.id}`"
            @submit.prevent="bind"
          >
            <select
              v-model="connectionId"
              class="s-input"
              aria-label="Connection"
              data-testid="bind-connection"
            >
              <option v-for="c in g.choices" :key="c.id" :value="c.id">
                {{ kindName(c.kind) }} · {{ c.id }}
              </option>
            </select>
            <input
              v-model="resource"
              type="text"
              required
              class="s-input name"
              aria-label="Resource"
              placeholder="Repository, channel or team"
              data-testid="bind-resource-input"
            />
            <button type="submit" class="s-btn" :disabled="writing" data-testid="bind-submit">
              Bind
            </button>
            <button type="button" class="s-btn" @click="closeForm">Cancel</button>
          </form>
          <p v-else class="s-note" :data-testid="`bind-none-${g.id}`">
            Nothing is connected for this group yet. An owner connects it under Integrations.
          </p>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.grid {
  max-width: 1000px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  align-items: start;
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding: 14px 16px;
  border-radius: var(--radius-lg);
}

.label {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
}

.resource {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--text-md);
}

.dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ink-muted);
}

.dot[data-status='connected'] {
  background: var(--status-done);
}

.dot[data-status='needs_attention'] {
  background: var(--status-waiting);
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.kind {
  font-weight: 500;
  white-space: nowrap;
}

.value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.bind {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.name {
  flex: 1 1 160px;
}
</style>
