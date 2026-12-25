<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane, dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { canManageProject, nextQuota, quotaLabel, quotaUsage, quotaValue } from './settings.adapter'

type QuotaSetting = components['schemas']['QuotaSetting']
type Usage = DataPlaneComponents['schemas']['QuotaUsageItem']

const props = defineProps<{ projectId: string | null }>()

const auth = useAuthStore()
const ui = useUiStore()

const items = ref<QuotaSetting[] | null>(null)
const usage = ref<Usage[]>([])
const etag = ref('')
const failed = ref(false)
const writing = ref(false)
let round = 0

const canManage = computed(
  () =>
    auth.canJudge &&
    canManageProject(auth.projects.find((p) => p.project.id === props.projectId)?.role),
)

const rows = computed(() =>
  (items.value ?? []).map((item) => {
    const counted = quotaUsage(item.scope, usage.value)
    return {
      item,
      ...quotaLabel(item.scope),
      value: quotaValue(item.scope, item.value),
      next: nextQuota(item.scope, item.value),
      used: counted
        ? `${quotaValue(item.scope, counted.used)} of ${quotaValue(item.scope, counted.limit ?? item.value)}`
        : 'not recorded',
    }
  }),
)

async function readQuotas(projectId: string) {
  try {
    const { data, response } = await controlPlane.GET('/projects/{project_id}/quotas', {
      params: { path: { project_id: projectId } },
    })
    if (!response.ok || !data) return null
    return { items: data.items, etag: response.headers.get('etag') ?? data.etag }
  } catch {
    return null
  }
}

async function readUsage(projectId: string): Promise<Usage[]> {
  try {
    await auth.ensureGatewayToken()
    const { data, response } = await dataPlane.GET('/quotas/usage', {
      params: { query: { project: projectId } },
    })
    return response.ok && data ? data.items : []
  } catch {
    // The settings stand on their own; "Used today" reads not recorded.
    return []
  }
}

async function load(): Promise<void> {
  const mine = ++round
  failed.value = false
  if (!props.projectId) return
  const projectId = props.projectId
  // The settings are not held back by the data plane's counters.
  void readUsage(projectId).then((counted) => {
    if (mine === round) usage.value = counted
  })
  const read = await readQuotas(projectId)
  if (mine !== round) return
  items.value = read?.items ?? null
  etag.value = read?.etag ?? ''
  failed.value = !read
}

// The put replaces the project's whole set; a click changes one value.
async function cycle(scope: string, value: number): Promise<void> {
  const projectId = props.projectId
  const held = items.value
  if (!projectId || !held || writing.value || !canManage.value) return
  const mine = round
  writing.value = true
  try {
    const { data, response, error } = await controlPlane.PUT('/projects/{project_id}/quotas', {
      params: { path: { project_id: projectId }, header: { 'If-Match': etag.value } },
      body: { items: held.map((q) => (q.scope === scope ? { ...q, value } : q)) },
    })
    if (response.ok && data) {
      ui.toast('Project quotas saved', 'done')
      if (mine !== round) return
      items.value = data.items
      etag.value = response.headers.get('etag') ?? data.etag
    } else if (response.status === 412) {
      ui.toast('Changed elsewhere. Reloaded.', 'failed')
      if (mine === round) await load()
    } else {
      const detail = (error as { detail?: string } | undefined)?.detail
      ui.toast(detail || 'Could not save quotas', 'failed')
    }
  } catch {
    ui.toast('Could not save quotas', 'failed')
  } finally {
    writing.value = false
  }
}

watch(
  () => props.projectId,
  () => {
    items.value = null
    usage.value = []
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <section class="quotas" data-testid="settings-quotas">
    <p v-if="!projectId" class="s-note">Select a project to view quotas.</p>
    <StateNote kind="error" v-else-if="failed" data-testid="quotas-error">
      The quotas could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!items">Loading quotas…</StateNote>
    <StateNote kind="empty" v-else-if="rows.length === 0">No quotas set.</StateNote>
    <template v-else>
      <div class="head" data-testid="quotas-head">
        <span>Scope</span><span>Limit</span><span>Value</span><span>Used today</span>
      </div>
      <div class="list">
        <div
          v-for="row in rows"
          :key="row.item.scope"
          class="s-card s-row quota"
          :data-testid="`quota-row-${row.item.scope}`"
        >
          <span class="scope">{{ row.scope }}</span>
          <span class="what">{{ row.name }}</span>
          <button
            v-if="canManage && row.next !== null"
            type="button"
            class="s-btn value"
            :disabled="writing"
            :aria-label="`${row.scope} · ${row.name}: ${row.value}. Change`"
            :data-testid="`quota-value-${row.item.scope}`"
            @click="cycle(row.item.scope, row.next)"
          >
            {{ row.value }}
          </button>
          <span v-else class="plain" :data-testid="`quota-value-${row.item.scope}`">{{
            row.value
          }}</span>
          <span class="used" :data-testid="`quota-used-${row.item.scope}`">{{ row.used }}</span>
        </div>
      </div>
    </template>
    <p v-if="projectId" class="s-note note" data-testid="quotas-note">
      The agent gateway counts quotas per session. Lab quota is spent only after the anti-gaming
      gates pass. An agent over a quota gets “wait”, not an error to retry.
    </p>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.quotas {
  max-width: 1000px;
}

.head,
.quota {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr) 140px 160px;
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

.scope {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.what,
.plain {
  font-size: var(--text-md);
}

.value {
  justify-self: start;
}

.used {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.note {
  margin-top: 14px;
}
</style>
