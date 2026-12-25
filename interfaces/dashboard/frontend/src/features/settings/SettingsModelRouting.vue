<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { useWrite } from './company.write'
import { canManageProject } from './settings.adapter'

type Routing = components['schemas']['Routing']
type Finding = Routing['check']['findings'][number]

// ADR-6 judges these two: their weights differ from the developer's.
const JUDGES = ['reviewer', 'qa']

const props = defineProps<{ projectId: string | null; projectName: string }>()

const auth = useAuthStore()
const ui = useUiStore()
const { busy, write } = useWrite()

const routing = ref<Routing | null>(null)
const failed = ref(false)
let round = 0

const canEdit = computed(
  () =>
    auth.canJudge &&
    canManageProject(auth.projects.find((p) => p.project.id === props.projectId)?.role),
)

const rows = computed(() =>
  (routing.value?.items ?? []).map((entry) => {
    const check = routing.value!.check
    const finding = check.findings.find((f) => f.role === entry.role) ?? null
    const passes =
      !finding && JUDGES.includes(entry.role) && (check.ok || check.findings.length > 0)
    return { entry, finding, passes }
  }),
)

// A finding for a role the table does not list still has to be read.
const unlisted = computed(() =>
  (routing.value?.check.findings ?? []).filter(
    (f) => !routing.value?.items.some((e) => e.role === f.role),
  ),
)

async function load(): Promise<void> {
  const mine = ++round
  routing.value = null
  failed.value = false
  if (!props.projectId) return
  try {
    const { data, response } = await controlPlane.GET('/models/routing', {
      params: { query: { project: props.projectId } },
    })
    if (mine !== round) return
    if (response.ok && data) routing.value = data
    else failed.value = true
  } catch {
    if (mine === round) failed.value = true
  }
}

async function fix(finding: Finding): Promise<void> {
  const current = routing.value
  const project = props.projectId
  if (!current || !project) return
  const mine = round
  const out = await write(
    () =>
      controlPlane.PUT('/models/routing', {
        params: { query: { project }, header: { 'If-Match': current.etag } },
        body: {
          items: current.items.map((e) => (e.role === finding.role ? { ...e, ...finding.fix } : e)),
        },
      }),
    'Could not change the routing',
    load,
  )
  if (!out?.data) return
  ui.toast(`${finding.role} now answers on ${finding.fix.model}`, 'done')
  if (mine === round) routing.value = out.data
}

watch(() => props.projectId, load, { immediate: true })
</script>

<template>
  <section v-if="projectId" data-testid="settings-model-routing">
    <div class="head">
      <h2 class="s-title">Routing · {{ projectName }}</h2>
      <span class="s-note">
        which model answers for each role · reviewer and qa must not share weights with dev (ADR-6)
      </span>
    </div>
    <StateNote kind="error" v-if="failed">Model routing could not be loaded.</StateNote>
    <StateNote kind="loading" v-else-if="!routing">Loading model routing…</StateNote>
    <template v-else>
      <p v-for="f in unlisted" :key="f.role" class="s-error">✕ {{ f.role }}: {{ f.detail }}</p>
      <div class="table" role="table" data-testid="routing-table">
        <div class="row header" role="row">
          <span role="columnheader">Role</span>
          <span role="columnheader">Model</span>
          <span role="columnheader">Source</span>
          <span role="columnheader">Fallback</span>
          <span role="columnheader">Check</span>
        </div>
        <div
          v-for="{ entry, finding, passes } in rows"
          :key="entry.role"
          class="row s-card"
          role="row"
          :data-testid="`route-${entry.role}`"
        >
          <span class="role" role="cell">{{ entry.role }}</span>
          <span class="model" role="cell">{{ entry.model }}</span>
          <span role="cell">{{ entry.source }}</span>
          <span class="fallback" role="cell">{{ entry.fallback ?? '—' }}</span>
          <span class="check" role="cell" :data-testid="`route-check-${entry.role}`">
            <template v-if="finding">
              <span class="bad">✕ {{ finding.detail }}</span>
              <button
                v-if="canEdit"
                type="button"
                class="s-btn"
                :disabled="busy"
                :data-testid="`route-fix-${entry.role}`"
                @click="fix(finding)"
              >
                Use {{ finding.fix.model }} via {{ finding.fix.source }}
              </button>
            </template>
            <span v-else-if="passes" class="good">✓ passes ADR-6</span>
          </span>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 10px;
}

.head .s-title {
  margin: 0;
}

.table {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.row {
  display: grid;
  grid-template-columns: 130px minmax(0, 1fr) 160px 120px minmax(0, 1.3fr);
  gap: 12px;
  align-items: center;
  padding: 9px 14px;
}

.row > span {
  min-width: 0;
  overflow-wrap: anywhere;
  font-size: var(--text-sm);
}

.header {
  padding-top: 0;
  padding-bottom: 2px;
  color: var(--ink-muted);
}

.row > .role,
.row > .model {
  font-family: var(--font-mono);
}

.row > .role {
  font-size: var(--text-md);
}

.model {
  color: var(--ink-secondary);
}

.fallback {
  color: var(--ink-muted);
}

.check {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
}

.bad {
  color: var(--status-failed);
}

.good {
  color: var(--status-done);
}
</style>
