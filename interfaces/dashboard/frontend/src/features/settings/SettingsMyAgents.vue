<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useUiStore } from '../../app/ui.store'
import { useWrite } from './company.write'
import {
  MCP_CLIENTS,
  MCP_TOOLS,
  defaultExpiry,
  expiry,
  lastUsed,
  mcpCommand,
  scopeText,
  type McpClient,
} from './you.adapter'

type Pat = components['schemas']['Pat']

const auth = useAuthStore()
const capabilities = useCapabilitiesStore()
const ui = useUiStore()
const { busy, write } = useWrite()

// Company sign-in is an Enterprise matter: Community does not name it (§16.4).
const plannedSignIn = computed(() =>
  capabilities.isCommunity
    ? ''
    : 'Planned: remote sign-in through your company SSO, with every action recorded as you.',
)

const client = ref<McpClient>('claude')
const pats = ref<Pat[] | null>(null)
const failed = ref(false)
const secret = ref<string | null>(null)

const live = computed(() => (pats.value ?? []).filter((p) => !p.revoked_at))

const name = ref('')
const chosen = ref<string[] | null>(null)
const expiresOn = ref(defaultExpiry(new Date()))
const decisionScope = ref(false)

// The first project is picked until the person picks.
const scope = computed(() => chosen.value ?? auth.projects.slice(0, 1).map((m) => m.project.id))
const ready = computed(
  () =>
    !!name.value.trim() &&
    scope.value.length > 0 &&
    !!expiresOn.value &&
    new Date(`${expiresOn.value}T00:00:00Z`) > new Date(),
)

function toggle(id: string): void {
  chosen.value = scope.value.includes(id)
    ? scope.value.filter((p) => p !== id)
    : [...scope.value, id]
}

async function load(): Promise<void> {
  try {
    const { data, response } = await controlPlane.GET('/me/pats')
    if (response.ok && data) pats.value = data.items
    else failed.value = true
  } catch {
    failed.value = true
  }
}

async function create(): Promise<void> {
  if (!ready.value) return
  secret.value = null
  const body = {
    name: name.value.trim(),
    project_scope: scope.value,
    expires_at: `${expiresOn.value}T00:00:00Z`,
    decision_scope: decisionScope.value,
  }
  const out = await write(
    () =>
      controlPlane.POST('/me/pats', {
        params: { header: { 'Idempotency-Key': `pat_${Date.now()}` } },
        body,
      }),
    'Could not create the token',
  )
  if (!out?.data) return
  const { secret: shown, ...pat } = out.data
  secret.value = shown
  pats.value = [pat, ...(pats.value ?? []).filter((p) => p.id !== pat.id)]
  name.value = ''
  decisionScope.value = false
  ui.toast(`Token "${pat.name}" created · the secret is shown once`, 'done')
}

async function revoke(pat: Pat): Promise<void> {
  const out = await write(
    () =>
      controlPlane.DELETE('/me/pats/{pat_id}', {
        params: { path: { pat_id: pat.id } },
      }),
    'Could not revoke the token',
  )
  if (!out) return
  pats.value = pats.value?.filter((p) => p.id !== pat.id) ?? null
  ui.toast(`${pat.name} revoked · it stops working now`, 'done')
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="you" data-testid="settings-my-agents">
    <div class="s-card connect" data-testid="mcp-card">
      <div class="head">
        <h2 class="s-title">Connect your agent</h2>
        <span class="s-note">
          Claude Code, Codex, Cursor or any MCP client · your subscription pays for your
          conversation, the factory pays for runs
        </span>
      </div>
      <div class="tabs">
        <button
          v-for="c in MCP_CLIENTS"
          :key="c.id"
          type="button"
          class="tab"
          :aria-pressed="client === c.id"
          :data-testid="`mcp-tab-${c.id}`"
          @click="client = c.id"
        >
          {{ c.label }}
        </button>
      </div>
      <pre class="command" data-testid="mcp-command">{{ mcpCommand(client) }}</pre>
      <p class="fine" data-testid="mcp-note">
        {{ plannedSignIn }} Today the MCP server is local stdio with a self-asserted actor and must
        not be exposed. The commands above are illustrative.
      </p>
    </div>

    <div>
      <h2 class="s-title">What your agent can do</h2>
      <div class="chips">
        <span
          v-for="tool in MCP_TOOLS"
          :key="tool.name"
          class="chip"
          :data-planned="tool.planned"
          :data-testid="`mcp-tool-${tool.name}`"
        >
          {{ tool.planned ? `${tool.name} · planned` : tool.name }}
        </span>
      </div>
      <p class="about">
        Writes ask you to confirm in your client. Planned: pull_task hands you the worktree and the
        session of a task and pauses the run; push_task sends your commit back, where frozen tests
        run first, then review and QA in a clean context.
      </p>
    </div>

    <div>
      <h2 class="s-title">Your connections</h2>
      <StateNote kind="error" v-if="failed" data-testid="pats-error"
        >Your tokens could not be loaded.</StateNote
      >
      <StateNote kind="loading" v-else-if="!pats">Loading tokens…</StateNote>
      <StateNote kind="empty" v-else-if="live.length === 0" data-testid="pats-empty"
        >No tokens yet.</StateNote
      >
      <ul v-else class="list">
        <li v-for="pat in live" :key="pat.id" class="s-card pat" data-testid="pat-row">
          <span class="name">
            {{ pat.name }}
            <span v-if="pat.decision_scope" class="flag" data-testid="pat-decision-flag">
              answers decisions
            </span>
          </span>
          <span class="scope" data-testid="pat-scope">
            {{ scopeText(pat.project_scope, auth.projects) }}
          </span>
          <span class="when">
            <span data-testid="pat-used">{{ lastUsed(pat) }}</span>
            <span data-testid="pat-expires">{{ expiry(pat, new Date()) }}</span>
          </span>
          <span>
            <button
              v-if="auth.canJudge"
              type="button"
              class="s-btn revoke"
              :disabled="busy"
              :aria-label="`Revoke ${pat.name}`"
              :data-testid="`pat-revoke-${pat.id}`"
              @click="revoke(pat)"
            >
              Revoke
            </button>
          </span>
        </li>
      </ul>
    </div>

    <form
      v-if="auth.canJudge"
      class="s-card create-form"
      data-testid="pat-create-form"
      @submit.prevent="create"
    >
      <h2 class="s-title">New token</h2>
      <div v-if="secret" class="secret" data-testid="pat-secret-banner">
        <strong>Copy the secret now. It is shown once.</strong>
        <code>{{ secret }}</code>
      </div>
      <label class="s-field">
        Name
        <input
          v-model="name"
          class="s-input"
          placeholder="Laptop · Claude Code"
          data-testid="pat-name-input"
        />
      </label>
      <fieldset class="checks">
        <legend>Projects</legend>
        <label v-for="m in auth.projects" :key="m.project.id" class="check">
          <input
            type="checkbox"
            :checked="scope.includes(m.project.id)"
            :data-testid="`pat-project-${m.project.id}`"
            @change="toggle(m.project.id)"
          />
          {{ m.project.name }}
        </label>
      </fieldset>
      <div class="options">
        <label class="check">
          Expires
          <input v-model="expiresOn" type="date" class="s-input" data-testid="pat-expires-input" />
        </label>
        <label class="check">
          <input v-model="decisionScope" type="checkbox" data-testid="pat-decision-scope" />
          May answer decisions
        </label>
        <button
          type="submit"
          class="s-btn s-btn-primary create"
          :disabled="!ready || busy"
          data-testid="pat-create-btn"
        >
          Create token
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.you {
  max-width: 1000px;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.connect {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px;
  border-radius: var(--radius-lg);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.head .s-title {
  margin: 0;
}

.tabs {
  align-self: flex-start;
  display: flex;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
}

.tab {
  padding: 5px 12px;
  border: 0;
  border-radius: var(--radius-6);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.tab[aria-pressed='true'] {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.command {
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.fine {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-muted);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chip {
  padding: 4px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.chip[data-planned='true'] {
  border-color: var(--status-waiting);
  color: var(--status-waiting);
}

.about {
  margin: 10px 0 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pat {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 200px 120px 90px;
  gap: 14px;
  align-items: center;
  padding: 10px 14px;
}

.name {
  min-width: 0;
  font-size: var(--text-md);
  overflow-wrap: anywhere;
}

.flag {
  display: block;
  font-size: var(--text-xs);
  color: var(--status-waiting);
}

.scope {
  min-width: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.when {
  display: flex;
  flex-direction: column;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.s-btn.revoke {
  color: var(--status-failed);
}

.create-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px;
  border-radius: var(--radius-lg);
}

.create-form .s-title {
  margin: 0;
}

.secret {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--status-done);
  border-radius: var(--radius-9);
  background: var(--status-done-tint);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.checks,
.options {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
}

.checks {
  margin: 0;
  padding: 0;
  border: 0;
  font-size: var(--text-sm);
}

.checks legend {
  margin-bottom: 6px;
  color: var(--ink-secondary);
}

.check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-sm);
}

.create {
  margin-left: auto;
}
</style>
