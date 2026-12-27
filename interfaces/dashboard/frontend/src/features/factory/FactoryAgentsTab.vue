<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
// Factory → Agents (v14 §8.1-8.4): the list, the agent's page and what will run.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import AgentBuilderModal from './AgentBuilderModal.vue'
import AgentFields from './AgentFields.vue'
import NewAgentModal from './NewAgentModal.vue'
import WhatWillRun from './WhatWillRun.vue'
import { kindOf } from './builder.adapter'
import {
  checks,
  effectiveYaml,
  execName,
  execOf,
  groupOf,
  isCustom,
  offReason,
  ROWS,
  SECTIONS,
  wordCount,
  type Group,
  type SectionId,
} from './agents.adapter'
import { useAgents } from './useAgents'
import type { Seed } from './useBuilder'

const props = defineProps<{
  scope: 'instance' | 'project'
  projectId: string | null
}>()

const auth = useAuthStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const {
  agents,
  failed,
  configs,
  sources,
  selectedId,
  selected,
  config,
  draft,
  versions,
  busy,
  errors,
  confirming,
  loadAgents,
  loadSources,
  select,
  patch,
  discard,
  measure,
  publish,
  publishUnmeasured,
  cancelPublish,
} = useAgents(
  () => props.scope,
  () => props.projectId,
)

const search = ref('')
const section = ref<SectionId>('essentials')
const creating = ref(false)
const duplicating = ref(false)
const copySeed = ref<Seed | undefined>(undefined)

const GROUPS: Group[] = ['Check', 'Write', 'Change code']

function agentExec(id: string): string {
  const agent = agents.value.find((a) => a.id === id)
  if (!agent) return ''
  return execOf(agent, configs.value[id]?.fields.find((f) => f.name === 'harness')?.value)
}

const listed = computed(() => {
  const q = search.value.trim().toLowerCase()
  return GROUPS.map((label) => ({
    label,
    items: agents.value
      .filter((a) => groupOf(a.template) === label && (!q || a.name.toLowerCase().includes(q)))
      .map((a) => {
        const found = configs.value[a.id]
        const model = found?.fields.find((f) => f.name === 'model')?.value
        const run = found?.what_will_run ?? []
        return {
          id: a.id,
          name: a.name,
          custom: isCustom(a),
          sub: [execName(agentExec(a.id)), model].filter(Boolean).join(' · '),
          dot: run.includes('same_family_as_dev')
            ? 'is-same-family'
            : run.includes('thin_prompt')
              ? 'is-thin'
              : '',
        }
      }),
  })).filter((group) => group.items.length)
})

const scopeSources = computed(() =>
  props.scope === 'project' && props.projectId
    ? sources.value.filter((s) => s.projects.some((p) => p.id === props.projectId))
    : sources.value,
)

/** Served values overlaid with the draft; a null change is a reset. */
const values = computed<Record<string, unknown>>(() => {
  const merged: Record<string, unknown> = {}
  for (const f of config.value?.fields ?? []) merged[f.name] = f.value
  for (const c of draft.value?.changes ?? []) if (c.value !== null) merged[c.field] = c.value
  return merged
})

const kind = computed(() => ({
  template: selected.value?.template ?? '',
  custom: selected.value ? isCustom(selected.value) : false,
}))

const exec = computed(() => (selected.value ? execOf(selected.value, values.value.harness) : ''))

const words = computed(() => {
  const prompt = values.value.prompt
  return typeof prompt === 'string' ? wordCount(prompt) : undefined
})

const note = computed(() => {
  if (!selected.value) return ''
  const name = selected.value.name.toLowerCase()
  const tail = 'values come from company → project → this agent; you only change what differs'
  const harnessRole =
    groupOf(kind.value.template) === 'Change code' && !kind.value.custom && exec.value !== 'kroker'
  if (harnessRole) return `agents/${name}/agent.yaml · harness role · ${tail}`
  const count = words.value === undefined ? '' : ` · ${words.value}-word prompt`
  return `agents/${name}/${count} · ${tail}`
})

const yaml = computed(() => {
  if (!selected.value || !config.value) return null
  const applied = Object.fromEntries(
    Object.entries(values.value).filter(([field]) => !offReason(field, exec.value, kind.value)),
  )
  if (exec.value !== 'kroker') applied.harness = exec.value
  else delete applied.harness
  const project =
    props.scope === 'project'
      ? (auth.projects.find((p) => p.project.id === props.projectId)?.project.name ?? null)
      : null
  return effectiveYaml(selected.value.name.toLowerCase(), project, applied)
})

const warnings = computed(() => checks(config.value?.what_will_run ?? [], words.value))

const changes = computed(() => draft.value?.changes ?? [])
const draftText = computed(() => {
  const n = changes.value.length
  const fields = changes.value.map((c) => c.field).join(', ')
  return `${n} unpublished change${n === 1 ? '' : 's'}: ${fields}`
})

/** The sections holding a row the draft changes. */
const edited = computed(() => {
  const found = new Set<SectionId>()
  for (const { field } of changes.value) {
    const home = SECTIONS.find((s) => ROWS[s.id].some((r) => r.field === field))
    found.add(home?.id ?? 'essentials')
  }
  return found
})

function wanted(query: string): string | null {
  const q = query.toLowerCase()
  const find = (test: (a: (typeof agents.value)[number]) => boolean) => agents.value.find(test)?.id
  return (
    find((a) => a.name.toLowerCase() === q || a.id === q || a.id === `def_${q}`) ??
    find((a) => a.template.toLowerCase() === q) ??
    null
  )
}

function pick(): void {
  const query = typeof route.query.agent === 'string' ? route.query.agent : ''
  const id =
    (query && wanted(query)) || selectedId.value || wanted('reviewer') || agents.value[0]?.id
  if (id) select(id)
}

function created(id: string, setupError: string | null): void {
  creating.value = false
  if (setupError) ui.toast(setupError, 'failed')
  void loadAgents().then(() => select(id))
}

/** A copy starts from the agent's job and prompt, drafted in the builder. */
function duplicate(): void {
  const agent = selected.value
  if (!agent) return
  const { job, prompt } = values.value
  copySeed.value = {
    name: `${agent.name}-copy`,
    description: typeof job === 'string' && job ? job : agent.name,
    instructions: typeof prompt === 'string' ? prompt : undefined,
    kind: kindOf(agent.template),
  }
  duplicating.value = true
}

// The builder's Test tab can have saved the agent already, so re-read on close.
function closeBuilder(): void {
  duplicating.value = false
  void loadAgents()
}

function copied(made: { agentId: string }): void {
  void loadAgents().then(() => select(made.agentId))
}

watch(() => route.query.agent, pick)

onMounted(async () => {
  void loadSources()
  await loadAgents()
  pick()
})
</script>

<template>
  <div class="agents-tab" data-testid="factory-agents-tab">
    <aside class="list" data-testid="agents-list">
      <div class="list-top">
        <input
          v-model="search"
          type="search"
          class="search"
          aria-label="Search agents"
          placeholder="Search agents"
          data-testid="agents-search"
        />
        <button
          v-if="auth.canJudge"
          type="button"
          class="btn is-primary"
          data-testid="new-agent-btn"
          @click="creating = true"
        >
          + New
        </button>
      </div>

      <StateNote kind="error" v-if="failed" data-testid="factory-agents-error">
        The agents could not be loaded.
      </StateNote>

      <div v-for="group in listed" :key="group.label" class="group">
        <span class="group-label">{{ group.label }}</span>
        <button
          v-for="a in group.items"
          :key="a.id"
          type="button"
          class="item"
          :class="{ 'is-on': selectedId === a.id }"
          :aria-pressed="selectedId === a.id"
          :data-testid="`agent-item-${a.id}`"
          @click="select(a.id)"
        >
          <span class="item-text">
            <span class="item-name">
              {{ a.name }}
              <span v-if="a.custom" class="new" :data-testid="`agent-new-${a.id}`">new</span>
            </span>
            <span class="item-sub" :data-testid="`agent-sub-${a.id}`">{{ a.sub }}</span>
          </span>
          <span class="dot" :class="a.dot" :data-testid="`agent-dot-${a.id}`" />
        </button>
      </div>
    </aside>

    <section class="detail" data-testid="agent-detail">
      <template v-if="selected">
        <header class="head">
          <div class="title-row">
            <span class="name" data-testid="agent-name">{{ selected.name }}</span>
            <span class="chip" data-testid="agent-template">{{ groupOf(selected.template) }}</span>
            <span class="chip" data-testid="agent-runtime">{{ execName(exec) }}</span>
            <span class="grow" />
            <button
              type="button"
              class="btn"
              data-testid="agent-see-pipeline"
              @click="router.push({ path: '/factory', query: { tab: 'pipeline' } })"
            >
              See in pipeline
            </button>
            <button
              v-if="auth.canJudge"
              type="button"
              class="btn"
              data-testid="agent-duplicate"
              @click="duplicate"
            >
              Duplicate
            </button>
          </div>
          <div class="note" data-testid="agent-note">{{ note }}</div>

          <div v-if="changes.length" class="draft" data-testid="agent-draft-bar">
            <span class="tag">Draft</span>
            <span class="draft-text" data-testid="agent-draft-text" :title="draftText">
              {{ draftText }}
            </span>
            <span class="grow" />
            <template v-if="auth.canJudge && confirming">
              <span class="ask" data-testid="agent-publish-confirm">
                Not measured. Publish anyway? The audit records it.
              </span>
              <button
                type="button"
                class="btn is-primary"
                :disabled="busy"
                data-testid="agent-publish-unmeasured"
                @click="publishUnmeasured"
              >
                Publish unmeasured
              </button>
              <button
                type="button"
                class="btn"
                data-testid="agent-publish-cancel"
                @click="cancelPublish"
              >
                Cancel
              </button>
            </template>
            <template v-else-if="auth.canJudge">
              <button
                type="button"
                class="btn"
                :disabled="busy"
                data-testid="agent-draft-discard"
                @click="discard"
              >
                Discard
              </button>
              <button
                type="button"
                class="btn"
                :disabled="busy"
                data-testid="agent-draft-measure"
                @click="measure"
              >
                Measure
              </button>
              <button
                type="button"
                class="btn is-primary"
                :disabled="busy"
                data-testid="agent-draft-publish"
                @click="publish"
              >
                Publish
              </button>
            </template>
          </div>

          <div role="tablist" class="sections">
            <button
              v-for="s in SECTIONS"
              :key="s.id"
              type="button"
              role="tab"
              class="section-tab"
              :class="{ 'is-on': section === s.id }"
              :aria-selected="section === s.id"
              :data-testid="`agent-sec-${s.id}`"
              @click="section = s.id"
            >
              {{ s.label
              }}<span
                v-if="edited.has(s.id)"
                class="section-dot"
                :data-testid="`agent-sec-dot-${s.id}`"
                >●</span
              >
            </button>
          </div>
        </header>

        <div class="body">
          <AgentFields
            v-if="config"
            :key="selected.id"
            :section="section"
            :config="config"
            :draft="draft"
            :values="values"
            :exec="exec"
            :kind="kind"
            :sources="scopeSources"
            :versions="versions"
            :can-judge="auth.canJudge"
            :busy="busy"
            :errors="errors"
            @patch="patch"
          />
        </div>
      </template>
    </section>

    <WhatWillRun :checks="warnings" :yaml="yaml" />

    <NewAgentModal
      v-if="creating"
      :sources="scopeSources"
      :scope="scope"
      @close="creating = false"
      @created="created"
    />
    <AgentBuilderModal
      :open="duplicating"
      mode="agent"
      :project-id="projectId"
      :seed="copySeed"
      @close="closeBuilder"
      @created="copied"
    />
  </div>
</template>

<style scoped>
.agents-tab {
  display: flex;
  height: 100%;
  min-height: 0;
}
.list {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  width: 260px;
  overflow: auto;
  padding: 16px 14px 24px;
  border-right: 1px solid var(--line);
}
.list-top {
  display: flex;
  gap: 6px;
}
.search {
  flex: 1;
  min-width: 0;
  padding: 6px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-size: var(--text-sm);
}
.group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.group-label {
  padding: 0 var(--space-2) var(--space-1);
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--ink-muted);
}
.item {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 6px 8px;
  border: none;
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  text-align: left;
  cursor: pointer;
}
.item.is-on {
  background: var(--ground-raised);
}
.item-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}
.item-name {
  font-size: var(--text-md);
  font-weight: 500;
}
.new {
  font-size: var(--text-xs);
  color: var(--status-waiting);
}
.item-sub {
  overflow: hidden;
  font-size: var(--text-xs);
  color: var(--ink-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: var(--radius-round);
}
.dot.is-same-family {
  background: var(--status-failed);
}
.dot.is-thin {
  background: var(--status-waiting);
}
.detail {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  container-type: inline-size;
}
.head {
  flex: none;
  padding: 18px 28px 0;
}
.title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.name {
  font-family: var(--font-mono);
  font-size: var(--text-22);
  font-weight: 600;
}
.chip {
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
}
.grow {
  flex: 1;
}
.note {
  margin-top: var(--space-1);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.draft {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: var(--space-3);
  padding: 8px 12px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-9);
  background: var(--status-waiting-tint);
  font-size: var(--text-sm);
}
.tag {
  font-weight: 600;
  color: var(--status-waiting);
}
.draft-text {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.btn {
  padding: 5px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.btn.is-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}
.btn:disabled {
  opacity: 0.45;
  cursor: default;
}
.sections {
  display: flex;
  gap: 18px;
  overflow-x: auto;
  margin-top: 14px;
  border-bottom: 1px solid var(--line);
}
.section-tab {
  flex: none;
  padding: 0 0 9px;
  border: none;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-md);
  white-space: nowrap;
  cursor: pointer;
}
.section-tab.is-on {
  border-bottom-color: var(--ink-primary);
  color: var(--ink-primary);
  font-weight: 600;
}
.section-dot {
  margin-left: 3px;
  color: var(--status-waiting);
  font-size: var(--text-9-5);
  vertical-align: top;
}
.body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 4px 28px 40px;
}

/* NFR-P7-13, D3: narrow windows. */
@media (max-width: 1279px) {
  .list {
    width: 220px;
  }
}
</style>
