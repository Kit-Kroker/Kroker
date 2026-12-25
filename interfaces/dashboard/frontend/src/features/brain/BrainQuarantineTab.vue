<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { ref, watch } from 'vue'
import { dataPlane } from '../../api/clients'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { authorTag, idempotencyKey, whenText } from './brain.adapter'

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
const now = ref(new Date())

// A late answer for a previous project is dropped.
let latest = 0

async function loadQuarantine(): Promise<void> {
  const read = ++latest
  const project = props.projectId
  items.value = []
  error.value = null
  loading.value = !!project
  if (!project) return
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/brain/quarantine', { params: { query: { project } } })
    if (read !== latest) return
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load quarantine'
      return
    }
    now.value = new Date()
    items.value = res.data.items
    report()
  } catch {
    if (read === latest) error.value = 'Could not load quarantine'
  } finally {
    if (read === latest) loading.value = false
  }
}

async function decideItem(
  item: QuarantineItem,
  decision: 'keep' | 'release_as_quoted',
): Promise<void> {
  if (!props.canMutate) return
  const read = latest
  busyId.value = item.id
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.POST('/brain/quarantine/{item_id}', {
      params: {
        path: { item_id: item.id },
        header: { 'Idempotency-Key': idempotencyKey('qdec') },
      },
      body: { decision },
    })
    if (read !== latest) return
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not decide quarantine item'
      return
    }
    items.value = items.value.map((row) => (row.id === item.id ? res.data! : row))
    report()
    ui.toast(decision === 'keep' ? 'Kept in quarantine' : 'Released as quoted text', 'done')
  } catch {
    if (read === latest) error.value = 'Could not decide quarantine item'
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
  <section class="quarantine-tab" data-testid="brain-quarantine-tab">
    <div class="column">
      <p class="intro">
        Documents that read like instructions to agents. While quarantined, no agent can read them.
        A person decides; Kroker never releases one on its own.
      </p>
      <StateNote kind="error" v-if="error" data-testid="brain-quarantine-error">{{
        error
      }}</StateNote>
      <StateNote kind="empty" v-if="!projectId"
        >Select a project to inspect quarantined versions.</StateNote
      >
      <StateNote kind="loading" v-else-if="loading">Loading quarantine…</StateNote>
      <StateNote
        kind="empty"
        v-else-if="items.length === 0 && !error"
        data-testid="brain-quarantine-empty"
      >
        Nothing in quarantine.
      </StateNote>

      <ul v-if="items.length" class="q-list">
        <li
          v-for="item in items"
          :key="item.id"
          class="q-card"
          :class="{ 'is-decided': item.decision !== null }"
          :data-testid="`quarantine-item-${item.id}`"
        >
          <div class="q-head">
            <span class="q-doc" data-testid="q-doc">
              document not recorded · v{{ item.version.number }}
            </span>
            <span class="q-author" data-testid="q-author">
              by {{ item.version.author.display_name ?? item.version.author.id }} ({{
                authorTag(item.version.author.kind)
              }}) · {{ whenText(item.version.created_at, now) }}
            </span>
          </div>
          <div class="q-passage" data-testid="q-passage">{{ decodeClassB(item.passage) }}</div>
          <span class="q-why" data-testid="q-why">Why: {{ decodeClassB(item.reason) }}</span>

          <span v-if="item.decision" class="decision" data-testid="quarantine-decision-state">
            {{ item.decision === 'keep' ? 'Kept quarantined' : 'Released as quoted text' }}
            <template v-if="item.decided_by">
              · {{ item.decided_by.display_name ?? item.decided_by.id }}
            </template>
          </span>
          <div v-else-if="canMutate" class="q-actions">
            <button
              type="button"
              class="keep"
              :disabled="busyId === item.id"
              :data-testid="`quarantine-keep-${item.id}`"
              @click="decideItem(item, 'keep')"
            >
              Keep quarantined
            </button>
            <button
              type="button"
              class="release"
              :disabled="busyId === item.id"
              :data-testid="`quarantine-release-${item.id}`"
              @click="decideItem(item, 'release_as_quoted')"
            >
              Release as quoted text
            </button>
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.quarantine-tab {
  padding: 18px 36px 28px;
}

.column {
  max-width: 980px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.intro {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-muted);
}

.q-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.q-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
}

.q-card.is-decided {
  border-color: var(--line);
}

.q-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.q-doc {
  font-family: var(--font-mono);
  font-size: var(--text-md);
  font-weight: 500;
}

.q-author {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.q-passage {
  align-self: stretch;
  padding: 8px 10px;
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.q-why,
.decision {
  font-size: var(--text-sm);
}

.decision {
  color: var(--ink-secondary);
}

.q-actions {
  display: flex;
  gap: 6px;
}

.keep,
.release {
  padding: 5px 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.keep {
  border-color: transparent;
  background: var(--ink-primary);
  color: var(--ground-canvas);
  font-weight: 500;
}
</style>
