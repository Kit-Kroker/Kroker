<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { canManageProject, nextSpaceAccess, spaceAccess } from './settings.adapter'

type BrainSpace = components['schemas']['BrainSpace']
type Role = keyof BrainSpace['role_permissions']

const ROLES: Role[] = ['researcher', 'builder', 'reviewer', 'auditor', 'coordinator']
const LOCKED = 'Lab rules are read-only to every agent role'

const props = defineProps<{ projectId: string | null }>()

const auth = useAuthStore()
const ui = useUiStore()

const spaces = ref<BrainSpace[] | null>(null)
const failed = ref(false)
const writing = ref(false)
let round = 0

const canManage = computed(
  () =>
    auth.canJudge &&
    canManageProject(auth.projects.find((p) => p.project.id === props.projectId)?.role),
)

const rows = computed(() =>
  ROLES.map((role) => ({
    role,
    cells: (spaces.value ?? []).map((space) => {
      const text = space.protected ? 'read 🔒' : spaceAccess(space.role_permissions[role])
      return {
        space,
        text,
        write: !space.protected && space.role_permissions[role].write,
        label: `${role} · ${space.name}: ${text}`,
      }
    }),
  })),
)

async function load(): Promise<void> {
  const mine = ++round
  failed.value = false
  if (!props.projectId) return
  let items: BrainSpace[] | null = null
  try {
    const { data, response } = await controlPlane.GET('/brain/spaces', {
      params: { query: { project: props.projectId } },
    })
    if (response.ok && data) items = data.items
  } catch {
    items = null
  }
  if (mine !== round) return
  spaces.value = items
  failed.value = !items
}

async function cycle(space: BrainSpace, role: Role): Promise<void> {
  if (space.protected || writing.value || !canManage.value) return
  const mine = round
  writing.value = true
  try {
    const { data, response, error } = await controlPlane.PUT('/brain/spaces/{space_id}', {
      params: { path: { space_id: space.id }, header: { 'If-Match': space.etag } },
      body: {
        role_permissions: {
          ...space.role_permissions,
          [role]: nextSpaceAccess(space.role_permissions[role]),
        },
        cap_mb: space.cap_mb ?? null,
      },
    })
    if (response.ok && data) {
      ui.toast(`Saved ${space.name} permissions`, 'done')
      if (mine !== round) return
      spaces.value = (spaces.value ?? []).map((s) => (s.id === space.id ? data : s))
    } else if (response.status === 412) {
      ui.toast('Changed elsewhere. Reloaded.', 'failed')
      if (mine === round) await load()
    } else {
      const detail = (error as { detail?: string } | undefined)?.detail
      ui.toast(detail || 'Could not save the space', 'failed')
    }
  } catch {
    ui.toast('Could not save the space', 'failed')
  } finally {
    writing.value = false
  }
}

watch(
  () => props.projectId,
  () => {
    spaces.value = null
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <section class="brain" data-testid="settings-brain-spaces">
    <header class="title-row">
      <h2 class="title">Brain spaces</h2>
      <span class="s-note"
        >what each agent role may do in each space · the gateway enforces it per session</span
      >
    </header>

    <p v-if="!projectId" class="s-note">Select a project to view Brain spaces.</p>
    <StateNote kind="error" v-else-if="failed" data-testid="brain-spaces-error">
      The Brain spaces could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!spaces">Loading Brain spaces…</StateNote>
    <StateNote kind="empty" v-else-if="spaces.length === 0">No Brain spaces yet.</StateNote>
    <template v-else>
      <div class="m-row m-head" :style="{ '--cols': spaces.length }" data-testid="brain-head">
        <span>Agent role</span>
        <span v-for="space in spaces" :key="space.id" class="space">{{ space.name }}</span>
      </div>
      <div class="m-list" :style="{ '--cols': spaces.length }">
        <div
          v-for="row in rows"
          :key="row.role"
          class="m-row"
          :data-testid="`brain-row-${row.role}`"
        >
          <span class="m-role">{{ row.role }}</span>
          <button
            v-for="cell in row.cells"
            :key="cell.space.id"
            type="button"
            class="m-cell"
            :class="{ 'is-write': cell.write }"
            :aria-label="cell.label"
            :title="cell.space.protected ? LOCKED : undefined"
            :disabled="cell.space.protected || !canManage || writing"
            :data-testid="`space-${cell.space.id}-${row.role}`"
            @click="cycle(cell.space, row.role)"
          >
            {{ cell.text }}
          </button>
        </div>
      </div>
      <p class="s-note note" data-testid="brain-note">
        No agent role can write scores, statuses or verdicts anywhere: those live in the system
        zone, outside Brain. Lab rules stay read-only to every role.
      </p>
    </template>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.brain {
  max-width: 1000px;
  margin-top: 26px;
}

.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 10px;
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.space {
  min-width: 0;
  overflow-wrap: anywhere;
}

.is-write {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.note {
  margin-top: 12px;
}
</style>
