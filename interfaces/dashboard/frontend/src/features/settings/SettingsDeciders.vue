<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { ROLES, canManageProject, holders, initials, roleLabel } from './settings.adapter'

type Member = components['schemas']['Member']
type Mapping = components['schemas']['Deciders']['mappings'][number]
type Binding = components['schemas']['Binding']

const props = defineProps<{ projectId: string | null }>()

const auth = useAuthStore()
const ui = useUiStore()

const mappings = ref<Mapping[] | null>(null)
const etag = ref('"0"')
const members = ref<Member[] | null>(null)
const bindings = ref<Binding[]>([])
const failed = ref(false)
const writing = ref(false)
let round = 0

const canManage = computed(
  () =>
    auth.canJudge &&
    canManageProject(auth.projects.find((p) => p.project.id === props.projectId)?.role),
)

async function read<T>(
  request: Promise<{ data?: T; response: Response }>,
): Promise<{ data: T; response: Response } | null> {
  try {
    const { data, response } = await request
    return response.ok && data ? { data, response } : null
  } catch {
    return null
  }
}

async function load(): Promise<void> {
  const mine = ++round
  failed.value = false
  if (!props.projectId) return
  const params = { path: { project_id: props.projectId } }
  const [table, page, bound] = await Promise.all([
    read(controlPlane.GET('/projects/{project_id}/deciders', { params })),
    read(controlPlane.GET('/projects/{project_id}/members', { params })),
    read(controlPlane.GET('/projects/{project_id}/bindings', { params })),
  ])
  if (mine !== round) return
  mappings.value = table?.data.mappings ?? null
  etag.value = table?.response.headers.get('ETag') ?? '"0"'
  failed.value = !table
  members.value = page?.data.items ?? null
  bindings.value = bound?.data.items ?? []
}

// A role the first decision reaches: the Inbox and chat, plus bound Slack
// channels (FR-ID-021).
const route = computed(() =>
  [
    'Inbox · chat',
    ...bindings.value.filter((b) => b.kind === 'slack').map((b) => `Slack ${b.resource}`),
  ].join(' · '),
)

function options(current: string): string[] {
  const roles: string[] = ROLES.filter((r) => r !== 'viewer')
  return roles.includes(current) ? roles : [...roles, current]
}

async function choose(index: number, event: Event): Promise<void> {
  const select = event.target as HTMLSelectElement
  const projectId = props.projectId
  const table = mappings.value
  const previous = table?.[index]?.role
  if (!projectId || !table || !previous) return
  const next = table.map((m, i) =>
    i === index ? { ...m, role: select.value as Mapping['role'] } : m,
  )
  const mine = round
  writing.value = true
  try {
    const { data, response, error } = await controlPlane.PUT('/projects/{project_id}/deciders', {
      params: { path: { project_id: projectId }, header: { 'If-Match': etag.value } },
      body: { mappings: next },
    })
    if (response.ok && data) {
      ui.toast('Who decides updated', 'done')
      if (mine !== round) return
      mappings.value = data.mappings
      etag.value = response.headers.get('ETag') ?? '"0"'
    } else if (response.status === 412) {
      ui.toast('Changed elsewhere. Reloaded.', 'failed')
      select.value = previous
      if (mine === round) await load()
    } else {
      select.value = previous
      const detail = (error as { detail?: string } | undefined)?.detail
      ui.toast(detail || 'Could not change the role', 'failed')
    }
  } catch {
    select.value = previous
    ui.toast('Could not change the role', 'failed')
  } finally {
    writing.value = false
  }
}

watch(
  () => props.projectId,
  () => {
    mappings.value = null
    members.value = null
    bindings.value = []
    etag.value = '"0"'
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="deciders" data-testid="settings-deciders">
    <p v-if="!projectId" class="s-note">Select a project to view decision routing.</p>
    <StateNote kind="error" v-else-if="failed" data-testid="deciders-error">
      The decision routing could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!mappings">Loading decision routing…</StateNote>
    <template v-else>
      <div class="head" data-testid="deciders-head">
        <span>Decision</span><span>Role</span><span>People</span><span>Reaches them in</span>
      </div>
      <div class="list">
        <div
          v-for="(m, index) in mappings"
          :key="m.decision_kind"
          class="s-card s-row decider"
          :data-testid="`decider-${m.decision_kind}`"
        >
          <span class="kind" :data-testid="`decider-kind-${m.decision_kind}`">{{
            m.decision_kind
          }}</span>
          <select
            v-if="canManage"
            class="s-input"
            :value="m.role"
            :disabled="writing"
            :aria-label="`Role for ${m.decision_kind}`"
            :data-testid="`decider-role-${m.decision_kind}`"
            @change="choose(index, $event)"
          >
            <option v-for="r in options(m.role)" :key="r" :value="r">{{ roleLabel(r) }}</option>
          </select>
          <span v-else class="role">{{ roleLabel(m.role) }}</span>
          <span class="people" :data-testid="`decider-people-${m.decision_kind}`">
            <template v-if="!members">not recorded</template>
            <span
              v-else-if="holders(m.role, members).length === 0"
              class="nobody"
              :data-testid="`decider-nobody-${m.decision_kind}`"
              >No one holds this role</span
            >
            <template v-else>
              <span
                v-for="(name, i) in holders(m.role, members)"
                :key="`${name}-${i}`"
                class="chip"
              >
                <span class="face" aria-hidden="true">{{ initials(name) }}</span>
                <span>{{ name }}</span>
              </span>
            </template>
          </span>
          <span class="route" :data-testid="`decider-route-${m.decision_kind}`">{{ route }}</span>
        </div>
      </div>
      <p class="s-note note" data-testid="deciders-note">
        The first decision wins on every surface, and each one records who made it (FR-1004).
      </p>
    </template>
  </div>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.deciders {
  max-width: 1000px;
}

.head,
.decider {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) 150px minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px;
}

.head {
  padding: 0 14px 8px;
  border: 1px solid transparent;
  border-width: 0 1px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.kind {
  font-family: var(--font-mono);
  font-size: var(--text-md);
  overflow-wrap: anywhere;
}

.role {
  font-size: var(--text-md);
}

.people {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: var(--text-sm);
}

.chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 2px 8px 2px 2px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
}

.face {
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--ground-raised);
  font-size: 9px;
  font-weight: 600;
}

.nobody {
  color: var(--status-waiting);
}

.route {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.note {
  margin-top: 14px;
}
</style>
