<script setup lang="ts">
import { ref, watch } from 'vue'
import { PrincipalAvatar } from '@kroker/ui'
import { dataPlane } from '../../api/clients'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'

type QuarantineItem = DataPlaneComponents['schemas']['QuarantineItem']

const props = defineProps<{
  projectId: string | null
  canMutate: boolean
}>()
const emit = defineEmits<{ undecided: [count: number] }>()

function report(): void {
  emit('undecided', items.value.filter((row) => row.decision === null).length)
}

const auth = useAuthStore()
const ui = useUiStore()

const items = ref<QuarantineItem[]>([])
const loading = ref(false)
const busyId = ref<string | null>(null)
const error = ref<string | null>(null)

function avatarKind(kind: string): 'person' | 'kroker' | 'agent' {
  if (kind === 'agent_session' || kind === 'agent') return 'agent'
  if (kind === 'kroker') return 'kroker'
  return 'person'
}

function nextIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadQuarantine(): Promise<void> {
  if (!props.projectId) {
    items.value = []
    return
  }
  loading.value = true
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/brain/quarantine', {
      params: { query: { project: props.projectId } },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load quarantine'
      items.value = []
      return
    }
    items.value = res.data.items
    report()
  } finally {
    loading.value = false
  }
}

async function decideItem(
  item: QuarantineItem,
  decision: 'keep' | 'release_as_quoted',
): Promise<void> {
  if (!props.canMutate) return
  busyId.value = item.id
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.POST('/brain/quarantine/{item_id}', {
      params: {
        path: { item_id: item.id },
        header: { 'Idempotency-Key': nextIdempotencyKey('qdec') },
      },
      body: { decision },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not decide quarantine item'
      return
    }
    items.value = items.value.map((row) => (row.id === item.id ? res.data! : row))
    report()
    ui.toast(decision === 'keep' ? 'Kept in quarantine' : 'Released as quoted text', 'done')
  } finally {
    busyId.value = null
  }
}

watch(
  () => props.projectId,
  () => {
    void loadQuarantine()
  },
  { immediate: true },
)
</script>

<template>
  <section class="quarantine-panel" data-testid="brain-quarantine-tab">
    <p v-if="!projectId" class="muted">Select a project to inspect quarantined versions.</p>
    <p v-else-if="loading" class="muted">Loading quarantine…</p>
    <p v-else-if="error" class="err" data-testid="brain-quarantine-error">{{ error }}</p>
    <p v-else-if="items.length === 0" class="muted" data-testid="brain-quarantine-empty">
      No versions waiting in quarantine.
    </p>

    <ul v-else class="q-list">
      <li
        v-for="item in items"
        :key="item.id"
        class="q-card"
        :data-testid="`quarantine-item-${item.id}`"
      >
        <div class="q-head">
          <div class="q-meta">
            <strong>v{{ item.version.number }}</strong>
            <PrincipalAvatar
              :kind="avatarKind(item.version.author.kind)"
              :name="item.version.author.display_name ?? item.version.author.id"
              :id="item.version.author.id"
              size="sm"
            />
            <span class="muted">{{ item.version.created_at }}</span>
          </div>
          <span v-if="item.decision" class="decision-badge" data-testid="quarantine-decision-state">
            {{ item.decision === 'keep' ? 'Kept quarantined' : 'Released as quoted text' }}
            <template v-if="item.decided_by">
              · {{ item.decided_by.display_name ?? item.decided_by.id }}
            </template>
          </span>
        </div>

        <p class="q-reason">{{ item.reason }}</p>
        <pre class="q-passage">{{ decodeClassB(item.passage) }}</pre>

        <div v-if="canMutate && item.decision === null" class="q-actions">
          <button
            type="button"
            class="btn-secondary"
            :disabled="busyId === item.id"
            :data-testid="`quarantine-keep-${item.id}`"
            @click="decideItem(item, 'keep')"
          >
            Keep quarantined
          </button>
          <button
            type="button"
            class="btn-primary"
            :disabled="busyId === item.id"
            :data-testid="`quarantine-release-${item.id}`"
            @click="decideItem(item, 'release_as_quoted')"
          >
            Release as quoted text
          </button>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.quarantine-panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.q-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.q-card {
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.q-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.q-meta {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.decision-badge {
  padding: 2px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.q-reason {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-waiting);
}

.q-passage {
  margin: 0;
  padding: var(--space-2);
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  white-space: pre-wrap;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.q-actions {
  display: flex;
  gap: var(--space-2);
  justify-content: flex-end;
}

.btn-primary {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  cursor: pointer;
}

.btn-secondary {
  padding: 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.muted {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.err {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
