<script setup lang="ts">
import { ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type BrainSpace = components['schemas']['BrainSpace']
type AgentRoleKey = keyof BrainSpace['role_permissions']

const ROLES: AgentRoleKey[] = ['researcher', 'builder', 'reviewer', 'auditor', 'coordinator']

const props = defineProps<{
  projectId: string | null
  canEdit: boolean
}>()

const ui = useUiStore()

const spaces = ref<BrainSpace[]>([])
const loading = ref(false)
const savingId = ref<string | null>(null)
const error = ref<string | null>(null)

async function loadSpaces(): Promise<void> {
  if (!props.projectId) {
    spaces.value = []
    return
  }
  loading.value = true
  error.value = null
  try {
    const res = await controlPlane.GET('/brain/spaces', {
      params: { query: { project: props.projectId } },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load Brain spaces'
      spaces.value = []
      return
    }
    spaces.value = res.data.items.map((space) => ({
      ...space,
      role_permissions: {
        researcher: { ...space.role_permissions.researcher },
        builder: { ...space.role_permissions.builder },
        reviewer: { ...space.role_permissions.reviewer },
        auditor: { ...space.role_permissions.auditor },
        coordinator: { ...space.role_permissions.coordinator },
      },
    }))
  } finally {
    loading.value = false
  }
}

function toggleWrite(space: BrainSpace, role: AgentRoleKey): void {
  if (!props.canEdit || space.protected) return
  const cell = space.role_permissions[role]
  cell.write = !cell.write
  if (cell.write) cell.read = true
}

function toggleRead(space: BrainSpace, role: AgentRoleKey): void {
  if (!props.canEdit || space.protected) return
  const cell = space.role_permissions[role]
  cell.read = !cell.read
  if (!cell.read) cell.write = false
}

function cellLabel(space: BrainSpace, role: AgentRoleKey): string {
  if (space.protected) return 'read 🔒'
  const cell = space.role_permissions[role]
  if (cell.read && cell.write) return 'read / write'
  if (cell.read) return 'read'
  return '—'
}

async function saveSpace(space: BrainSpace): Promise<void> {
  if (!props.canEdit || space.protected) return
  savingId.value = space.id
  error.value = null
  try {
    const res = await controlPlane.PUT('/brain/spaces/{space_id}', {
      params: {
        path: { space_id: space.id },
        header: { 'If-Match': space.etag },
      },
      body: {
        role_permissions: space.role_permissions,
        cap_mb: space.cap_mb ?? null,
      },
    })
    if (res.response.status === 412) {
      error.value = 'Space changed elsewhere (stale ETag). Reloaded.'
      await loadSpaces()
      return
    }
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not save Brain space'
      return
    }
    spaces.value = spaces.value.map((item) => (item.id === space.id ? res.data! : item))
    ui.toast(`Saved "${space.name}" permissions`, 'done')
  } finally {
    savingId.value = null
  }
}

watch(
  () => props.projectId,
  () => {
    void loadSpaces()
  },
  { immediate: true },
)
</script>

<template>
  <section class="settings-section" data-testid="settings-brain-spaces">
    <h2 class="section-title">Agent access · Brain spaces</h2>
    <p class="hint">
      Matrix of agent role × Brain space (read / write / —). Protected Lab rules are read-only for
      every agent role.
    </p>

    <p v-if="!projectId" class="muted">Select a project to view Brain spaces.</p>
    <p v-else-if="loading" class="muted">Loading Brain spaces…</p>
    <template v-else>
      <p v-if="error" class="err" data-testid="brain-spaces-error">{{ error }}</p>

      <div class="spaces-list">
        <article
          v-for="space in spaces"
          :key="space.id"
          class="space-card"
          :data-testid="`brain-space-card-${space.id}`"
        >
          <header class="space-head">
            <div class="space-title-row">
              <strong>{{ space.name }}</strong>
              <span v-if="space.protected" class="lock-chip">Protected 🔒</span>
            </div>
            <span class="cap-label">
              Cap:
              {{
                space.cap_mb !== null && space.cap_mb !== undefined ? `${space.cap_mb} MB` : 'None'
              }}
            </span>
          </header>

          <table class="matrix-table">
            <thead>
              <tr>
                <th>Role</th>
                <th>Access</th>
                <th v-if="canEdit && !space.protected">Edit</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="role in ROLES" :key="role">
                <td class="mono">{{ role }}</td>
                <td :data-testid="`space-${space.id}-${role}`">{{ cellLabel(space, role) }}</td>
                <td v-if="canEdit && !space.protected" class="toggle-cell">
                  <label class="toggle-opt">
                    <input
                      type="checkbox"
                      :checked="space.role_permissions[role].read"
                      @change="toggleRead(space, role)"
                    />
                    <span>read</span>
                  </label>
                  <label class="toggle-opt">
                    <input
                      type="checkbox"
                      :checked="space.role_permissions[role].write"
                      @change="toggleWrite(space, role)"
                    />
                    <span>write</span>
                  </label>
                </td>
              </tr>
            </tbody>
          </table>

          <div v-if="canEdit && !space.protected" class="card-actions">
            <button
              type="button"
              class="btn-primary"
              :disabled="savingId === space.id"
              :data-testid="`save-space-${space.id}`"
              @click="saveSpace(space)"
            >
              {{ savingId === space.id ? 'Saving…' : 'Save space' }}
            </button>
          </div>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.section-title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.hint,
.muted {
  margin: 0 0 var(--space-3);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.spaces-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.space-card {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.space-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.space-title-row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.lock-chip {
  padding: 2px 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.cap-label {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.matrix-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}

.matrix-table th,
.matrix-table td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
}

.mono {
  font-family: var(--font-mono);
}

.toggle-cell {
  display: flex;
  gap: var(--space-3);
}

.toggle-opt {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.card-actions {
  display: flex;
  justify-content: flex-end;
}

.btn-primary {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
}

.err {
  margin: 0 0 var(--space-2);
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
