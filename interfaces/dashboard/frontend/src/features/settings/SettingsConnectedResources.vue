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
  gap: var(--sp-3);
}
.section-title {
  margin: 0;
  font-size: var(--fs-lg);
}
.list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--sp-2) var(--sp-3);
  border: 1px solid var(--border-subtle);
  border-radius: var(--rad-sm, 6px);
  background: var(--bg-panel);
}
.row > div {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}
.add-row {
  display: grid;
  grid-template-columns: 140px 140px 1fr auto;
  gap: var(--sp-2);
}
.chip {
  font-size: var(--fs-xs);
  padding: 2px 6px;
  border-radius: var(--rad-sm, 4px);
  border: 1px solid var(--border-subtle);
  background: var(--bg-surface);
}
.input {
  padding: var(--sp-1) var(--sp-2);
  border: 1px solid var(--border-subtle);
  border-radius: var(--rad-sm, 6px);
  background: var(--bg-surface);
  color: var(--ink-primary);
  font-size: var(--fs-sm);
}
.btn {
  padding: var(--sp-1) var(--sp-3);
  border: 1px solid var(--border-subtle);
  border-radius: var(--rad-sm, 6px);
  background: var(--bg-surface);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--fs-xs);
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--ink-on-accent, var(--ink-primary));
}
.muted {
  color: var(--ink-muted);
  font-size: var(--fs-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
