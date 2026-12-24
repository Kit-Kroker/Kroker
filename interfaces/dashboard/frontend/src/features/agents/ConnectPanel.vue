<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'
import {
  CLIENT_FAMILY,
  CLIENT_LABELS,
  ROLE_TOOLS,
  type AgentClient,
  type AgentRole,
} from './connected.adapter'

type AgentConnection = components['schemas']['AgentConnection']
type Project = { id: string; name: string }

const props = defineProps<{
  projects: Project[]
  selectedProjectId: string | null
  principal: { id: string; name: string }
}>()
const emit = defineEmits<{ created: [session: AgentConnection] }>()

const ui = useUiStore()

const CLIENTS = Object.keys(CLIENT_LABELS) as AgentClient[]
const ROLES = Object.keys(ROLE_TOOLS) as AgentRole[]

const client = ref<AgentClient>('claude_code')
const behalf = ref<'me' | 'project'>('me')
const role = ref<AgentRole>('builder')
const family = ref(CLIENT_FAMILY.claude_code)
const pickedProject = ref<string | null>(null)
const creating = ref(false)
const error = ref<string | null>(null)
const created = ref<{ command: string; role: AgentRole } | null>(null)

const project = computed(
  () =>
    props.projects.find((p) => p.id === (props.selectedProjectId ?? pickedProject.value)) ??
    props.projects[0],
)

watch(client, (next) => {
  family.value = CLIENT_FAMILY[next]
})

async function create(): Promise<void> {
  if (creating.value) return
  const target = project.value
  const declared = family.value.trim()
  error.value = null
  if (!target) {
    error.value = 'Select a project.'
    return
  }
  if (!declared) {
    error.value = 'Enter the model family.'
    return
  }
  creating.value = true
  try {
    const res = await controlPlane.POST('/agent-connections', {
      params: { header: { 'Idempotency-Key': idempotencyKey('conn') } },
      body: {
        client: client.value,
        on_behalf_of: behalf.value === 'me' ? props.principal.id : target.id,
        role: role.value,
        project: { id: target.id, name: target.name },
        model_family: declared,
      },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not create agent connection.'
      return
    }
    created.value = { command: res.data.command, role: res.data.session.role }
    ui.toast(`Connected · role ${res.data.session.role} locked`, 'done')
    emit('created', res.data.session)
  } catch {
    error.value = 'Could not create agent connection.'
  } finally {
    creating.value = false
  }
}

async function copy(): Promise<void> {
  if (!created.value) return
  try {
    await navigator.clipboard.writeText(created.value.command)
    ui.toast('Command copied to clipboard', 'done')
  } catch {
    ui.toast('Could not copy the command', 'failed')
  }
}
</script>

<template>
  <form class="panel" data-testid="connect-agent-panel" @submit.prevent="create">
    <div class="side">
      <span class="heading">Connect over MCP</span>

      <div class="group" role="group" aria-label="Client">
        <span class="label">Client</span>
        <div class="pills">
          <button
            v-for="c in CLIENTS"
            :key="c"
            type="button"
            class="pill"
            :aria-pressed="client === c"
            :data-testid="`connect-client-${c}`"
            @click="client = c"
          >
            {{ CLIENT_LABELS[c] }}
          </button>
        </div>
      </div>

      <div
        v-if="!selectedProjectId && projects.length > 1"
        class="group"
        role="group"
        aria-label="Project"
      >
        <span class="label">Project</span>
        <div class="pills">
          <button
            v-for="p in projects"
            :key="p.id"
            type="button"
            class="pill"
            :aria-pressed="project?.id === p.id"
            :data-testid="`connect-project-${p.id}`"
            @click="pickedProject = p.id"
          >
            {{ p.name }}
          </button>
        </div>
      </div>

      <div class="group" role="group" aria-label="On behalf of">
        <span class="label">On behalf of</span>
        <div class="pills">
          <button
            type="button"
            class="pill"
            :aria-pressed="behalf === 'me'"
            data-testid="connect-behalf-me"
            @click="behalf = 'me'"
          >
            Me ({{ principal.name }})
          </button>
          <button
            v-if="project"
            type="button"
            class="pill"
            :aria-pressed="behalf === 'project'"
            data-testid="connect-behalf-project"
            @click="behalf = 'project'"
          >
            {{ project.name }}
          </button>
        </div>
      </div>

      <div class="group" role="group" aria-label="Role">
        <span class="label">Role · locked for every session</span>
        <div class="pills">
          <button
            v-for="r in ROLES"
            :key="r"
            type="button"
            class="pill"
            :aria-pressed="role === r"
            :data-testid="`connect-role-${r}`"
            @click="role = r"
          >
            {{ r }}
          </button>
        </div>
      </div>

      <label class="group">
        <span class="label">Model family · declared</span>
        <input v-model="family" type="text" class="input" data-testid="connect-family" />
      </label>

      <div v-if="created" class="created" data-testid="created-command-banner">
        <span class="label">
          Command for role {{ created.role }} · shown once, closing this panel discards it
        </span>
        <code class="command">{{ created.command }}</code>
        <button type="button" class="pill" data-testid="connect-copy" @click="copy">Copy</button>
      </div>
      <div v-else class="command hint" data-testid="command-hint">
        The command is shown once, after Create connection.
      </div>

      <p v-if="error" class="err" data-testid="connect-error">{{ error }}</p>
      <div>
        <button type="submit" class="primary" :disabled="creating" data-testid="connect-submit">
          Create connection
        </button>
      </div>
    </div>

    <div class="side tools" data-testid="connect-role-tools">
      <span class="subheading">Tools this agent will get</span>
      <span v-for="tool in ROLE_TOOLS[role]" :key="tool" class="tool">✓ {{ tool }}</span>
      <span class="never" data-testid="never-available-line">
        Never available to agents: score · approve · verify · registry write · hidden set · lab
        rules write
      </span>
      <span class="note">
        Tools come from the agent gateway. Quotas from Settings → Quotas apply from the first call.
      </span>
    </div>
  </form>
</template>

<style scoped>
.panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
  max-width: 1300px;
  padding: 16px 18px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-lg);
  background: var(--ground-shell);
}

.side {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.side.tools {
  gap: 6px;
}

.heading {
  font-size: var(--text-lg);
  font-weight: 600;
}

.subheading {
  font-size: var(--text-md);
  font-weight: 600;
}

.group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.label {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.pill {
  align-self: flex-start;
  padding: 4px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-muted);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.pill[aria-pressed='true'] {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.input {
  max-width: 240px;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
}

.created {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.command {
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.command.hint {
  font-family: inherit;
  color: var(--ink-muted);
}

.primary {
  padding: 7px 14px;
  border: none;
  border-radius: var(--radius-7);
  background: var(--ink-primary);
  color: var(--ground-canvas);
  font: inherit;
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}

.tool {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}

.never {
  margin-top: 6px;
  font-size: var(--text-sm);
  color: var(--status-failed);
}

.note {
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-muted);
}

.err {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--status-failed);
}
</style>
