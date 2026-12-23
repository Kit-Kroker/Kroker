<script setup lang="ts">
import { computed, ref } from 'vue'
import { Modal } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'
import { useWrite } from './company.write'
import { groupOf } from './settings.adapter'

type Connection = components['schemas']['Connection']
type Review = components['schemas']['ConnectionReview']

const props = defineProps<{
  kind: string
  name: string
  group: string
  connection: Connection | null
}>()
const emit = defineEmits<{
  close: []
  requested: []
  reload: []
  saved: [connection: Connection]
}>()

const ui = useUiStore()
const { busy, write } = useWrite()

// Fixed when the dialog opens: a re-read never swaps one dialog for the other.
const manage = !!props.connection && props.connection.status !== 'not_connected'
const scopes = ref(props.connection?.scopes.join(', ') ?? '')
const review = ref<Review | null>(null)
const confirming = ref(false)

const scopeList = computed(() =>
  scopes.value
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean),
)

const groupLine = computed(() => {
  const group = groupOf(props.kind)
  if (group === 'work' || group === 'support') {
    return `+ triage source: ${props.name} items open chats in the owning project`
  }
  if (group === 'product') return '+ agents: test mode only · live keys never leave hosting'
  return '+ projects bind it in Project → Connected resources'
})

async function requestReview(): Promise<void> {
  const out = await write(
    () =>
      controlPlane.POST('/connections', {
        params: { header: { 'Idempotency-Key': `con_${props.kind}_${Date.now()}` } },
        body: { kind: props.kind, scopes: scopeList.value },
      }),
    'Could not request the connection',
  )
  if (!out?.data) return
  review.value = out.data
  emit('requested')
}

async function save(): Promise<void> {
  const current = props.connection
  if (!current) return
  const out = await write(
    () =>
      controlPlane.PATCH('/connections/{connection_id}', {
        params: { path: { connection_id: current.id }, header: { 'If-Match': current.etag } },
        body: { scopes: scopeList.value },
      }),
    'Could not update the connection',
    () => emit('reload'),
  )
  if (!out?.data) return
  ui.toast('Connection updated', 'done')
  emit('saved', out.data)
}

async function disconnect(): Promise<void> {
  const current = props.connection
  if (!current) return
  if (!confirming.value) {
    confirming.value = true
    return
  }
  const out = await write(
    () =>
      controlPlane.DELETE('/connections/{connection_id}', {
        params: { path: { connection_id: current.id } },
      }),
    'Could not disconnect',
  )
  if (!out) return
  ui.toast('Integration disconnected', 'done')
  emit('reload')
  emit('close')
}
</script>

<template>
  <Modal
    :open="true"
    :title="manage ? name : `Connect ${name}`"
    :top="160"
    style="width: 580px"
    data-testid="connect-modal"
    @close="emit('close')"
  >
    <span class="s-note">{{ group }}</span>
    <template v-if="manage && connection">
      <p class="text">{{ connection.detail }}</p>
      <dl class="facts">
        <dt>egress host</dt>
        <dd class="mono">{{ connection.egress_host }}</dd>
        <dt>projects</dt>
        <dd>{{ connection.projects.map((p) => p.name).join(', ') || 'none' }}</dd>
      </dl>
      <label class="s-field">
        Scopes (comma-separated)
        <input v-model="scopes" class="s-input" data-testid="manage-scopes" />
      </label>
    </template>
    <template v-else>
      <p class="text">
        You authorize in {{ name }}; Kroker stores the credential in the vault and hands agents only
        short-lived, per-run tokens.
      </p>
      <label v-if="!review" class="s-field">
        Scopes (comma-separated)
        <input v-model="scopes" class="s-input" data-testid="connect-scopes" />
      </label>
      <template v-else>
        <ul class="diff" data-testid="connect-diff">
          <li>+ egress allow: {{ review.egress_host }}</li>
          <li>+ credential in the vault (E-59) · agents get per-run tokens only</li>
          <li>{{ groupLine }}</li>
          <li>scopes: {{ review.scopes.join(', ') || 'none' }}</li>
        </ul>
        <p class="text" data-testid="connect-pending">
          The connection takes effect when consent completes in {{ name }}. Until then it reads Not
          connected.
        </p>
      </template>
    </template>

    <template #footer>
      <span class="s-note foot-note">Owners only · recorded in the audit log</span>
      <template v-if="manage">
        <button
          type="button"
          class="s-btn"
          data-testid="manage-disconnect"
          :disabled="busy"
          @click="disconnect"
        >
          {{ confirming ? 'Confirm disconnect' : 'Disconnect' }}
        </button>
        <button
          type="button"
          class="s-btn s-btn-primary"
          data-testid="manage-save"
          :disabled="busy"
          @click="save"
        >
          Save
        </button>
      </template>
      <button
        v-else-if="review"
        type="button"
        class="s-btn"
        data-testid="connect-close"
        @click="emit('close')"
      >
        Close
      </button>
      <template v-else>
        <button type="button" class="s-btn" @click="emit('close')">Cancel</button>
        <button
          type="button"
          class="s-btn s-btn-primary"
          data-testid="connect-review"
          :disabled="busy"
          @click="requestReview"
        >
          Review
        </button>
      </template>
    </template>
  </Modal>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.text {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.facts {
  margin: 0;
  display: grid;
  grid-template-columns: 100px minmax(0, 1fr);
  gap: 3px 8px;
  font-size: var(--text-sm);
}

.facts dt {
  color: var(--ink-muted);
}

.facts dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.mono {
  font-family: var(--font-mono);
}

.diff {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
}

.diff li {
  padding: 7px 12px;
  border-bottom: 1px solid var(--line);
  background: var(--status-done-tint);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.foot-note {
  align-self: center;
  margin-right: auto;
}
</style>
