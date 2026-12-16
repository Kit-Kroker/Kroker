<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type Binding = components['schemas']['Binding']

const props = defineProps<{
  projectId: string | null
  canEdit: boolean
}>()

const ui = useUiStore()
const items = ref<Binding[]>([])
const etag = ref<string>('"0"')
const loading = ref(false)
const newConnection = ref('con_github')
const newKind = ref('github')
const newResource = ref('')

async function load(): Promise<void> {
  if (!props.projectId) return
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/projects/{project_id}/bindings', {
      params: { path: { project_id: props.projectId } },
    })
    if (response.ok && data) {
      items.value = data.items
      etag.value = data.etag
    }
  } finally {
    loading.value = false
  }
}

async function save(next: Binding[]): Promise<void> {
  if (!props.projectId) return
  const { data, response } = await controlPlane.PUT('/projects/{project_id}/bindings', {
    params: {
      path: { project_id: props.projectId },
      header: { 'If-Match': etag.value },
    },
    body: { items: next },
  })
  if (response.ok && data) {
    items.value = data.items
    etag.value = data.etag
    ui.toast('Connected resources updated', 'done')
  } else if (response.status === 412) {
    ui.toast('Bindings changed elsewhere — reloaded', 'failed')
    await load()
  }
}

async function addBinding(): Promise<void> {
  if (!newResource.value.trim()) return
  const next: Binding[] = [
    ...items.value,
    { connection: newConnection.value, kind: newKind.value, resource: newResource.value.trim() },
  ]
  newResource.value = ''
  await save(next)
}

async function removeBinding(idx: number): Promise<void> {
  const next = items.value.filter((_, i) => i !== idx)
  await save(next)
}

watch(
  () => props.projectId,
  () => {
    void load()
  },
)

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="settings-panel" data-testid="settings-connected-resources">
    <h2 class="section-title">Connected resources</h2>
    <p v-if="!projectId" class="muted">Select a project to manage connected resources.</p>
    <p v-else-if="loading" class="muted">Loading bindings…</p>
    <template v-else>
      <p v-if="items.length === 0" class="muted">Nothing bound to this project yet.</p>
      <ul v-else class="list">
        <li v-for="(b, idx) in items" :key="`${b.kind}-${b.resource}-${idx}`" class="row">
          <div>
            <span class="chip">{{ b.kind }}</span>
            <strong class="mono">{{ b.resource }}</strong>
            <span class="muted">({{ b.connection }})</span>
          </div>
          <button
            v-if="canEdit"
            type="button"
            class="btn"
            :data-testid="`unbind-${idx}`"
            @click="removeBinding(idx)"
          >
            Unbind
          </button>
        </li>
      </ul>

      <form v-if="canEdit" class="add-row" @submit.prevent="addBinding">
        <input v-model="newKind" type="text" class="input" placeholder="kind (github/slack)" />
        <input v-model="newConnection" type="text" class="input" placeholder="con_github" />
        <input
          v-model="newResource"
          type="text"
          class="input"
          placeholder="org/repo or channel"
          data-testid="bind-resource-input"
        />
        <button type="submit" class="btn btn-primary" data-testid="bind-submit">Bind</button>
      </form>
    </template>
  </div>
</template>

<style scoped>
.settings-panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.section-title {
  margin: 0;
  font-size: var(--text-lg);
}
.list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-canvas);
}
.row > div {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.add-row {
  display: grid;
  grid-template-columns: 140px 140px 1fr auto;
  gap: var(--space-2);
}
.chip {
  font-size: var(--text-xs);
  padding: 2px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
  background: var(--ground-raised);
}
.input {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-sm);
}
.btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--ink-inverse, var(--ink-primary));
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
