<script setup lang="ts">
import { ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type BuilderSession = components['schemas']['BuilderSession']
type DryRunResult = components['schemas']['AgentDryRunResult']

const props = defineProps<{
  open: boolean
  mode: 'step' | 'agent' | 'automation'
  agentId: string
  stage?: 'understand' | 'design' | 'build' | 'ship'
}>()

const emit = defineEmits<{
  close: []
  saved: []
}>()

const ui = useUiStore()

const session = ref<BuilderSession | null>(null)
const messages = ref<{ id: string; kind: 'person' | 'assistant'; text: string }[]>([])
const promptText = ref('')
const rightTab = ref<'configure' | 'test'>('configure')
const sending = ref(false)
const testing = ref(false)
const dryRun = ref<DryRunResult | null>(null)
const draftName = ref('security-review')
const draftOutput = ref<'check report' | 'document' | 'code change'>('check report')
const draftInstructions = ref('')
const error = ref<string | null>(null)

async function startSession(): Promise<void> {
  if (!props.open) return
  error.value = null
  const { data, response } = await controlPlane.POST('/builder/sessions', {
    params: { header: { 'Idempotency-Key': `bld_${Date.now()}` } },
    body: { mode: props.mode, agent_id: props.agentId },
  })
  if (response.ok && data) {
    session.value = data
  } else {
    error.value = 'Could not start builder session'
  }
}

async function sendMessage(): Promise<void> {
  if (!promptText.value.trim()) return
  const text = promptText.value.trim()
  promptText.value = ''
  messages.value.push({ id: `local_${Date.now()}`, kind: 'person', text })
  if (!session.value) return
  sending.value = true
  try {
    const { data, response } = await controlPlane.POST('/builder/sessions/{session_id}/messages', {
      params: {
        path: { session_id: session.value.id },
        header: { 'Idempotency-Key': `bldmsg_${Date.now()}` },
      },
      body: { text },
    })
    if (response.ok && data) {
      messages.value.push({
        id: `sys_${Date.now()}`,
        kind: 'assistant',
        text: `Drafted "${draftName.value}" (${draftOutput.value}) in shadow.`,
      })
    }
  } finally {
    sending.value = false
  }
}

async function runDryRun(): Promise<void> {
  testing.value = true
  try {
    const { data, response } = await controlPlane.POST('/agents/{agent_id}/dry-run', {
      params: {
        path: { agent_id: props.agentId },
        header: { 'Idempotency-Key': `dry_${Date.now()}` },
      },
    })
    if (response.ok && data) {
      dryRun.value = data
    }
  } finally {
    testing.value = false
  }
}

function saveShadow(): void {
  ui.toast(
    props.mode === 'step'
      ? `Added "${draftName.value}" as shadow step (${props.stage ?? 'build'})`
      : `Saved "${draftName.value}" as shadow agent`,
    'done',
  )
  emit('saved')
  emit('close')
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      messages.value = []
      dryRun.value = null
      rightTab.value = 'configure'
      void startSession()
    }
  },
  { immediate: true },
)
</script>

<template>
  <div
    v-if="open"
    class="builder-overlay"
    role="dialog"
    aria-modal="true"
    aria-label="Agent builder"
    data-testid="agent-builder-modal"
  >
    <div class="builder-dialog">
      <header class="builder-header">
        <div>
          <h2 class="builder-title">
            {{
              mode === 'step'
                ? 'Add a shadow step'
                : mode === 'agent'
                  ? 'New agent'
                  : 'New automation'
            }}
          </h2>
          <span class="builder-sub">Starts in shadow · never publishes on its own</span>
        </div>
        <button type="button" class="btn" data-testid="builder-close" @click="emit('close')">
          Close
        </button>
      </header>

      <div class="builder-body">
        <section class="builder-chat" aria-label="Builder conversation">
          <div class="chat-log">
            <p v-if="messages.length === 0" class="muted">
              Describe what this {{ mode }} should do. Every field on the right stays editable.
            </p>
            <div
              v-for="m in messages"
              :key="m.id"
              class="chat-msg"
              :class="m.kind === 'person' ? 'is-person' : 'is-assistant'"
            >
              <strong>{{ m.kind === 'person' ? 'You' : 'Kroker' }}:</strong> {{ m.text }}
            </div>
          </div>
          <form class="chat-form" @submit.prevent="sendMessage">
            <input
              v-model="promptText"
              type="text"
              class="input"
              placeholder="e.g. review migrations for safety"
              data-testid="builder-prompt-input"
            />
            <button type="submit" class="btn btn-primary" :disabled="sending">Send</button>
          </form>
        </section>

        <section class="builder-right" aria-label="Draft configuration and test">
          <div class="tab-row">
            <button
              type="button"
              class="tab-btn"
              :class="{ 'is-active': rightTab === 'configure' }"
              data-testid="builder-tab-configure"
              @click="rightTab = 'configure'"
            >
              Configure
            </button>
            <button
              type="button"
              class="tab-btn"
              :class="{ 'is-active': rightTab === 'test' }"
              data-testid="builder-tab-test"
              @click="rightTab = 'test'"
            >
              Test
            </button>
          </div>

          <div v-if="rightTab === 'configure'" class="config-form">
            <label class="field">
              <span>Name</span>
              <input v-model="draftName" type="text" class="input" data-testid="builder-name" />
            </label>
            <label class="field">
              <span>Typed output</span>
              <select v-model="draftOutput" class="input" data-testid="builder-output">
                <option value="check report">check report</option>
                <option value="document">document</option>
                <option value="code change">code change</option>
              </select>
            </label>
            <label class="field">
              <span>Instructions</span>
              <textarea
                v-model="draftInstructions"
                rows="4"
                class="input"
                placeholder="Check rules and escalation criteria"
              />
            </label>
            <p v-if="session" class="muted mono">Session: {{ session.id }}</p>
            <p v-if="error" class="err-text">{{ error }}</p>
          </div>

          <div v-else class="test-panel" data-testid="builder-test-panel">
            <div class="test-head">
              <span class="muted">Replay draft read-only on recent runs (nothing written).</span>
              <button
                type="button"
                class="btn"
                :disabled="testing"
                data-testid="builder-run-test"
                @click="runDryRun"
              >
                {{ testing ? 'Running…' : 'Run on last 5 runs' }}
              </button>
            </div>
            <ul v-if="dryRun" class="dry-list">
              <li v-for="r in dryRun.runs" :key="r.run" class="dry-row">
                <span class="mono">{{ r.run }}</span>
                <span class="verdict-chip">{{ r.verdict }}</span>
                <span>{{ r.detail }}</span>
              </li>
            </ul>
          </div>

          <footer class="builder-footer">
            <button
              type="button"
              class="btn btn-primary"
              data-testid="builder-save-shadow"
              @click="saveShadow"
            >
              {{ mode === 'step' ? 'Add as shadow step' : 'Save in shadow' }}
            </button>
          </footer>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.builder-overlay {
  position: fixed;
  inset: 0;
  z-index: 60;
  background: var(--backdrop, var(--ground-shell));
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
}
.builder-dialog {
  width: min(1040px, 100%);
  height: min(680px, 90vh);
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg, 10px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.builder-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--line);
}
.builder-title {
  margin: 0;
  font-size: var(--text-md);
}
.builder-sub {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.builder-body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 1fr 1fr;
}
.builder-chat,
.builder-right {
  display: flex;
  flex-direction: column;
  padding: var(--space-4);
  min-height: 0;
}
.builder-chat {
  border-right: 1px solid var(--line);
}
.chat-log {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.chat-msg {
  padding: var(--space-2);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  font-size: var(--text-sm);
}
.chat-form {
  display: flex;
  gap: var(--space-2);
  margin-top: var(--space-3);
}
.tab-row {
  display: flex;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
}
.tab-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
}
.tab-btn.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
  border-color: var(--accent);
}
.config-form {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.input {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-sm);
}
.test-panel {
  flex: 1;
  overflow-y: auto;
}
.test-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
}
.dry-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.dry-row {
  display: grid;
  grid-template-columns: auto auto 1fr;
  gap: var(--space-2);
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  font-size: var(--text-xs);
}
.verdict-chip {
  padding: 1px 6px;
  border-radius: var(--radius-sm, 4px);
  background: var(--ground-raised);
  border: 1px solid var(--line);
}
.builder-footer {
  display: flex;
  justify-content: flex-end;
  padding-top: var(--space-3);
  border-top: 1px solid var(--line);
}
.btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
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
.err-text {
  color: var(--status-failed);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
