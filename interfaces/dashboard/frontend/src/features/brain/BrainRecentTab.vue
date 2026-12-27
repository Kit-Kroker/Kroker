<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { PrincipalAvatar } from '@kroker/ui'
import { dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { avatarKind, editView, idempotencyKey } from './brain.adapter'

type EditRow = components['schemas']['EditRow']

const props = defineProps<{
  projectId: string | null
  authorFilter: 'everyone' | 'people' | 'agents' | 'kroker'
  canMutate: boolean
  isProjectOwner: boolean
}>()

const auth = useAuthStore()
const ui = useUiStore()

const edits = ref<EditRow[]>([])
const now = ref(new Date())
const loading = ref(false)
const busyId = ref<string | null>(null)
const error = ref<string | null>(null)

const rows = computed(() =>
  edits.value.map((row) => ({ row, view: editView(row, props.isProjectOwner, now.value) })),
)

// Each read is numbered, so a late answer for another project or filter is
// dropped.
let latest = 0

async function load(): Promise<void> {
  const read = ++latest
  const project = props.projectId
  edits.value = []
  error.value = null
  loading.value = !!project
  if (!project) return
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/brain/edits', {
      params: { query: { project, author: props.authorFilter } },
    })
    if (read !== latest) return
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load recent edits'
      return
    }
    now.value = new Date()
    edits.value = res.data.items
  } catch {
    if (read === latest) error.value = 'Could not load recent edits'
  } finally {
    if (read === latest) loading.value = false
  }
}

async function revert(row: EditRow): Promise<void> {
  if (!props.canMutate) return
  const read = latest
  const params = (prefix: string) => ({
    path: { version_id: row.version.id },
    header: { 'Idempotency-Key': idempotencyKey(prefix) },
  })
  const fail = (message: string) => {
    if (read === latest) error.value = message
  }
  busyId.value = row.version.id
  error.value = null
  try {
    await auth.ensureGatewayToken()
    if (row.document.space.protected && !props.isProjectOwner) {
      const res = await dataPlane.POST('/brain/versions/{version_id}/revert-request', {
        params: params('revreq'),
      })
      if (res.response.ok && res.data) ui.toast(`Asked Owner to revert (${res.data.id})`, 'done')
      else fail(res.error?.detail ?? 'Could not request Owner revert')
      return
    }
    const res = await dataPlane.POST('/brain/versions/{version_id}/revert', {
      params: params('revver'),
    })
    if (!res.response.ok || !res.data) {
      fail(res.error?.detail ?? 'Could not revert edit')
      return
    }
    ui.toast(`Reverted v${row.version.number} in v${res.data.number}`, 'done')
    if (read === latest) await load()
  } catch {
    fail('Could not revert edit')
  } finally {
    busyId.value = null
  }
}

watch(() => [props.projectId, props.authorFilter], load, { immediate: true })
</script>

<template>
  <section class="edits-tab" data-testid="brain-edits-tab">
    <div class="column">
      <StateNote kind="error" v-if="error" data-testid="brain-edits-error">{{ error }}</StateNote>
      <StateNote kind="empty" v-if="!projectId"
        >Select a project to see its recent edits.</StateNote
      >
      <StateNote kind="loading" v-else-if="loading">Loading recent edits…</StateNote>
      <StateNote
        kind="empty"
        v-else-if="rows.length === 0 && !error"
        data-testid="brain-edits-empty"
      >
        No recent edits for this filter.
      </StateNote>

      <div
        v-for="{ row, view } in rows"
        :key="`${row.version.id}-${row.time}`"
        class="row"
        :data-testid="`brain-edit-row-${row.version.id}`"
      >
        <PrincipalAvatar
          :kind="avatarKind(row.author.kind)"
          :name="view.who"
          :id="row.author.id"
          size="sm"
          :show-label="false"
        />
        <span class="who">{{ view.who }}</span>
        <span class="tag" data-testid="edit-tag">{{ view.tag }}</span>
        <span class="doc">
          <span data-testid="edit-doc">{{ view.path }}</span>
          <span
            v-if="view.typeNote"
            class="note"
            :class="{ 'is-flagged': view.flagged }"
            data-testid="edit-type"
          >
            {{ view.typeNote }}
          </span>
        </span>
        <span class="version">{{ view.version }}</span>
        <span class="when">{{ view.when }}</span>
        <span>
          <button
            v-if="canMutate && view.revertLabel"
            type="button"
            class="revert"
            :disabled="busyId === row.version.id"
            :data-testid="`edit-revert-${row.version.id}`"
            @click="revert(row)"
          >
            {{ view.revertLabel }}
          </button>
        </span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.edits-tab {
  padding: 18px 36px 28px;
}

.column {
  max-width: 1100px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.row {
  display: grid;
  grid-template-columns: 24px 150px 70px minmax(0, 1fr) 90px 130px 190px;
  gap: 12px;
  align-items: center;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
}

.who {
  font-size: var(--text-md);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.tag,
.when {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.doc,
.version {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.version {
  color: var(--ink-secondary);
}

.doc {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 8px;
}

.note {
  white-space: nowrap;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.note.is-flagged {
  color: var(--status-waiting);
}

.revert {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}
</style>
