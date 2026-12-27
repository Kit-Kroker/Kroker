<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
// Factory → Harnesses (v14 §9): who runs an agent's loop, what Kroker controls
// in each, and the registry to install from.
import { computed, onMounted, ref } from 'vue'
import { Modal } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'
import { detailLine, listed, registry, statusView, usedBy } from './harnesses.adapter'

type Harness = components['schemas']['Harness']

const emit = defineEmits<{ changed: [] }>()

const auth = useAuthStore()
const ui = useUiStore()

const items = ref<Harness[]>([])
const loading = ref(true)
const failed = ref(false)
const adding = ref(false)
const installingId = ref<string | null>(null)
const installError = ref<string | null>(null)

const rows = computed(() => listed(items.value))
const available = computed(() => registry(items.value))
const canInstall = computed(() => auth.canJudge && auth.isCompanyOwner)

const COLUMNS = [
  'Runs the loop',
  'Limits access',
  'Asks a person',
  'Session visible',
  'Counts cost',
  'Status',
  'Used by',
]
const CAPABILITIES = [
  { id: 'limits', label: 'Limits access', field: 'limits_access' },
  { id: 'asks', label: 'Asks a person', field: 'asks_a_person' },
  { id: 'visible', label: 'Session visible', field: 'session_visible' },
  { id: 'cost', label: 'Counts cost', field: 'counts_cost' },
] as const

async function load(): Promise<void> {
  try {
    const { data, response } = await controlPlane.GET('/harnesses')
    failed.value = !response.ok || !data
    if (response.ok && data) items.value = data.items
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

function open(): void {
  installError.value = null
  adding.value = true
}

async function install(harness: Harness): Promise<void> {
  if (installingId.value) return
  installingId.value = harness.id
  installError.value = null
  const fallback = `Could not install ${harness.name}`
  try {
    const { data, error, response } = await controlPlane.POST('/harnesses/{harness_id}/install', {
      params: {
        path: { harness_id: harness.id },
        header: { 'Idempotency-Key': idempotencyKey('har') },
      },
    })
    if (!response.ok || !data) {
      installError.value = error?.detail ?? fallback
      return
    }
    items.value = items.value.map((h) => (h.id === harness.id ? data : h))
    ui.toast(`${data.name} installed`, 'done')
    emit('changed')
  } catch {
    installError.value = fallback
  } finally {
    installingId.value = null
  }
}

onMounted(() => void load())
</script>

<template>
  <div class="harnesses" data-testid="factory-harnesses-tab">
    <div class="intro">
      <p class="lede" data-testid="harnesses-lede">
        Who runs the agent’s loop. Kroker runs it, or a harness does: a coding agent working in the
        task worktree that Kroker fences, records and pays for. Each harness enforces different
        things.
      </p>
      <button
        type="button"
        class="add"
        data-testid="add-harness"
        :disabled="!canInstall"
        :title="canInstall ? undefined : 'Only a company owner installs a harness'"
        @click="open"
      >
        + Add harness
      </button>
    </div>

    <StateNote kind="loading" v-if="loading" data-testid="harnesses-loading"
      >Loading harnesses…</StateNote
    >
    <StateNote kind="error" v-else-if="failed" data-testid="harnesses-error">
      Could not load harnesses
    </StateNote>
    <StateNote kind="empty" v-else-if="!rows.length" data-testid="harnesses-empty">
      No harnesses are installed.
    </StateNote>
    <table v-else class="table" role="table" data-testid="harnesses-table">
      <thead>
        <tr class="grid head" role="row">
          <th v-for="column in COLUMNS" :key="column" role="columnheader">{{ column }}</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="h in rows"
          :key="h.id"
          class="grid row"
          role="row"
          :data-testid="`harness-row-${h.id}`"
        >
          <td role="cell" class="who">
            <span class="name">{{ h.name }}</span>
            <span class="detail" data-testid="harness-detail">{{ detailLine(h) }}</span>
          </td>
          <td v-for="c in CAPABILITIES" :key="c.id" role="cell">
            <span
              class="mark"
              role="img"
              :class="h[c.field] ? 'is-yes' : 'is-no'"
              :aria-label="`${c.label}: ${h[c.field] ? 'yes' : 'no'}`"
              :data-testid="`harness-cell-${c.id}`"
              >{{ h[c.field] ? '✓' : '✕' }}</span
            >
          </td>
          <td role="cell">
            <span
              class="status"
              :class="`is-${statusView(h.status).tone}`"
              data-testid="harness-status"
              >{{ statusView(h.status).text }}</span
            >
          </td>
          <td role="cell">
            <span
              class="used"
              data-testid="harness-used"
              :title="h.used_by.length ? h.used_by.join(', ') : undefined"
              >{{ usedBy(h.used_by) }}</span
            >
          </td>
        </tr>
      </tbody>
    </table>

    <div class="rules" data-testid="harnesses-rules">
      <span class="rules-title">Company rules</span> · Strict containment: a harness that enforces
      nothing is refused · A judge runs where its model is checked by id (ADR-6) · A new harness
      runs one benchmark case before any agent can use it · Version drift is reported by sdlc doctor
    </div>
    <p class="footnote" data-testid="harnesses-footnote">
      Today harnesses receive provider keys through their environment; the per-run proxy token is
      planned. Planned: SDK harness, sandbox, A2A.
    </p>

    <Modal
      :open="adding"
      title="Add a harness"
      data-testid="add-harness-dialog"
      @close="adding = false"
    >
      <p v-if="installError" class="note is-error" role="alert" data-testid="add-harness-error">
        {{ installError }}
      </p>
      <StateNote kind="empty" v-if="!available.length" data-testid="registry-empty">
        Nothing left to install from the registry.
      </StateNote>
      <ul v-else class="registry">
        <li v-for="h in available" :key="h.id" :data-testid="`registry-row-${h.id}`">
          <span class="name">{{ h.name }}</span>
          <span class="detail">{{ h.detail.version }}</span>
          <button
            type="button"
            class="install"
            :data-testid="`install-harness-${h.id}`"
            :disabled="installingId !== null"
            @click="install(h)"
          >
            {{ installingId === h.id ? 'Installing…' : 'Install' }}
          </button>
        </li>
      </ul>
    </Modal>
  </div>
</template>

<style scoped>
.harnesses {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  max-width: 1200px;
  padding: 20px 36px 48px;
}
.intro {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-3);
}
.lede {
  max-width: 780px;
  margin: 0;
  color: var(--ink-secondary);
  font-size: var(--text-md);
  line-height: 1.5;
}
.add {
  flex: none;
  padding: 7px 13px;
  border: 0;
  border-radius: var(--radius-md);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
}
.add:disabled {
  opacity: 0.45;
  cursor: default;
}
.table {
  display: block;
  overflow-x: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
}
.table thead,
.table tbody {
  display: block;
  min-width: 800px;
}
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) repeat(4, 110px) 170px 90px;
  gap: 8px;
  align-items: center;
  padding: 10px 16px;
}
.grid th,
.grid td {
  min-width: 0;
  padding: 0;
  text-align: left;
}
.head {
  padding-block: 9px;
  background: var(--ground-shell);
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.head th {
  font-weight: 400;
}
.row {
  border-top: 1px solid var(--line);
  font-size: var(--text-md);
}
.who {
  display: flex;
  flex-direction: column;
}
.name {
  font-weight: 600;
}
.detail {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mark {
  font-weight: 600;
}
.mark.is-yes {
  color: var(--status-done);
}
.mark.is-no {
  color: var(--status-failed);
}
.status {
  font-size: var(--text-sm);
}
.status.is-ready {
  color: var(--ink-secondary);
}
.status.is-refused {
  color: var(--status-failed);
}
.status.is-other {
  color: var(--status-waiting);
}
.used {
  color: var(--ink-muted);
  font-size: var(--text-sm);
}
.rules {
  padding: 12px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  color: var(--ink-secondary);
  font-size: var(--text-sm);
  line-height: 1.6;
}
.rules-title {
  color: var(--ink-primary);
  font-weight: 600;
}
.footnote,
.note {
  margin: 0;
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.note.is-error {
  color: var(--status-failed);
}
.registry {
  margin: 0;
  padding: 0;
  list-style: none;
}
.registry li {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 9px 0;
  border-bottom: 1px solid var(--line);
  font-size: var(--text-md);
}
.install {
  margin-left: auto;
  padding: 5px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.install:disabled {
  opacity: 0.45;
  cursor: default;
}
</style>
