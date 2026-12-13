<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PrincipalAvatar } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import { decodeClassB } from '../../shared/classB'
import ChatCard from './ChatCard.vue'
import ChatRightPanel from './ChatRightPanel.vue'

type Thread = components['schemas']['Thread']
type Message = components['schemas']['Message']
type Run = components['schemas']['Run']
type Decision = components['schemas']['Decision']
type Person = components['schemas']['Person']
type Principal = components['schemas']['Principal']

const MAX_MESSAGE_CHARS = 4000

const props = withDefaults(
  defineProps<{
    threadId?: string | null
    compact?: boolean
  }>(),
  {
    threadId: undefined,
    compact: false,
  },
)

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const activeThreadId = computed<string | null>(() => {
  if (props.threadId !== undefined) return props.threadId
  const param = route.params.id
  if (typeof param === 'string' && param.length > 0) return param
  return shell.threads[0]?.id ?? null
})

const thread = ref<Thread | null>(null)
const threadEtag = ref<string>('"0"')
const messages = ref<Message[]>([])
const run = ref<Run | null>(null)
const decisions = ref<Decision[]>([])
const people = ref<Person[]>([])
const showAddPerson = ref(false)
const loading = ref(false)
const error = ref<string | null>(null)

const composerText = ref('')
const composerError = ref<string | null>(null)
const sending = ref(false)

const newChatText = ref('')
const newChatError = ref<string | null>(null)
const creatingChat = ref(false)

const cardBusyId = ref<string | null>(null)
const cardErrors = ref<Record<string, string>>({})
const decisionBusyId = ref<string | null>(null)
const decisionErrors = ref<Record<string, string>>({})

const canWriteChat = computed(() => auth.canStartWork && auth.canJudge)

const isPinned = computed(() => {
  if (!thread.value) return false
  const pinned = auth.preferences?.pinned_threads ?? []
  return thread.value.pinned || pinned.includes(thread.value.id)
})

const participantIds = computed(
  () => new Set((thread.value?.participants ?? []).map((p) => p.person.id)),
)

const availablePeople = computed(() => people.value.filter((p) => !participantIds.value.has(p.id)))

const openDecisions = computed(() => decisions.value.filter((d) => d.state === 'open'))

function avatarKind(principal: Principal | null): 'person' | 'agent' | 'kroker' {
  if (!principal) return 'kroker'
  if (principal.kind === 'kroker') return 'kroker'
  if (principal.kind === 'agent_session') return 'agent'
  return 'person'
}

function principalName(principal: Principal | null): string {
  if (!principal) return 'System'
  return principal.display_name ?? principal.id
}

function newIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadThread(id: string): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const [threadRes, messagesRes] = await Promise.all([
      controlPlane.GET('/chat/threads/{thread_id}', {
        params: { path: { thread_id: id } },
      }),
      controlPlane.GET('/chat/threads/{thread_id}/messages', {
        params: { path: { thread_id: id } },
      }),
    ])

    if (!threadRes.response.ok || !threadRes.data) {
      thread.value = null
      messages.value = []
      run.value = null
      decisions.value = []
      error.value = threadRes.error?.detail ?? threadRes.error?.title ?? 'Could not load chat'
      return
    }

    thread.value = threadRes.data
    threadEtag.value = threadRes.response.headers.get('etag') ?? '"0"'
    messages.value = messagesRes.response.ok && messagesRes.data ? messagesRes.data.items : []

    if (threadRes.data.run_id) {
      const [runRes, decRes] = await Promise.all([
        controlPlane.GET('/runs/{run_id}', {
          params: { path: { run_id: threadRes.data.run_id } },
        }),
        controlPlane.GET('/runs/{run_id}/decisions', {
          params: { path: { run_id: threadRes.data.run_id } },
        }),
      ])
      run.value = runRes.response.ok && runRes.data ? runRes.data : null
      decisions.value = decRes.response.ok && decRes.data ? decRes.data.items : []
    } else {
      run.value = null
      decisions.value = []
    }
  } catch {
    error.value = 'Could not load chat'
  } finally {
    loading.value = false
  }
}

async function togglePin(): Promise<void> {
  if (!thread.value || !auth.preferences) return
  const current = auth.preferences.pinned_threads ?? []
  const id = thread.value.id
  const next = current.includes(id) ? current.filter((x) => x !== id) : [...current, id]
  const ok = await auth.updatePreferences({ pinned_threads: next })
  if (ok) {
    thread.value = { ...thread.value, pinned: next.includes(id) }
  }
}

async function setVisibility(visibility: 'project' | 'participants_only'): Promise<void> {
  if (!thread.value || !canWriteChat.value || thread.value.visibility === visibility) return
  const {
    data,
    response,
    error: err,
  } = await controlPlane.PATCH('/chat/threads/{thread_id}', {
    params: {
      path: { thread_id: thread.value.id },
      header: { 'If-Match': threadEtag.value },
    },
    body: { visibility },
  })
  if (response.ok && data) {
    thread.value = data
    const nextEtag = response.headers.get('etag')
    if (nextEtag) threadEtag.value = nextEtag
    ui.toast(
      visibility === 'project' ? 'Chat visible to project' : 'Chat visible to participants only',
      'done',
    )
  } else {
    ui.toast(err?.detail ?? err?.title ?? 'Could not update visibility', 'failed')
  }
}

async function openAddPerson(): Promise<void> {
  showAddPerson.value = !showAddPerson.value
  if (showAddPerson.value && people.value.length === 0) {
    const { data, response } = await controlPlane.GET('/people')
    if (response.ok && data) {
      people.value = data.items
    }
  }
}

async function addParticipant(userId: string): Promise<void> {
  if (!thread.value) return
  const {
    data,
    response,
    error: err,
  } = await controlPlane.PUT('/chat/threads/{thread_id}/participants/{user_id}', {
    params: { path: { thread_id: thread.value.id, user_id: userId } },
  })
  if (response.ok && data) {
    thread.value = data
    showAddPerson.value = false
  } else {
    ui.toast(err?.detail ?? err?.title ?? 'Could not add participant', 'failed')
  }
}

async function removeParticipant(userId: string): Promise<void> {
  if (!thread.value) return
  const {
    data,
    response,
    error: err,
  } = await controlPlane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', {
    params: { path: { thread_id: thread.value.id, user_id: userId } },
  })
  if (response.ok && data) {
    thread.value = data
  } else {
    ui.toast(err?.detail ?? err?.title ?? 'Could not remove participant', 'failed')
  }
}

async function sendMessage(): Promise<void> {
  if (!thread.value || !canWriteChat.value) return
  const text = composerText.value.trim()
  if (!text) {
    composerError.value = 'Write a message before sending.'
    return
  }
  if (text.length > MAX_MESSAGE_CHARS) {
    composerError.value = `Message exceeds ${MAX_MESSAGE_CHARS} characters (${text.length}).`
    return
  }
  composerError.value = null
  sending.value = true
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/chat/threads/{thread_id}/messages', {
      params: {
        path: { thread_id: thread.value.id },
        header: { 'Idempotency-Key': newIdempotencyKey('msg') },
      },
      body: { text },
    })
    if (!response.ok || !data) {
      composerError.value = err?.detail ?? err?.title ?? 'Could not send message'
      return
    }
    messages.value = [...messages.value, data]
    composerText.value = ''
  } finally {
    sending.value = false
  }
}

async function createNewThread(): Promise<void> {
  if (!canWriteChat.value) return
  const text = newChatText.value.trim()
  if (!text) {
    newChatError.value = 'Describe the work to start a chat.'
    return
  }
  if (text.length > MAX_MESSAGE_CHARS) {
    newChatError.value = `Message exceeds ${MAX_MESSAGE_CHARS} characters.`
    return
  }
  const projectId = auth.selectedProjectId ?? auth.projects[0]?.project.id
  if (!projectId) {
    newChatError.value = 'No project selected.'
    return
  }
  newChatError.value = null
  creatingChat.value = true
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/chat/threads', {
      params: { header: { 'Idempotency-Key': newIdempotencyKey('thr') } },
      body: { project_id: projectId, text },
    })
    if (!response.ok || !data) {
      newChatError.value = err?.detail ?? err?.title ?? 'Could not create chat'
      return
    }
    newChatText.value = ''
    await shell.refresh(auth.visibleProjectIds, auth.selectedProjectId)
    void router.push(`/chat/${data.thread.id}`)
  } finally {
    creatingChat.value = false
  }
}

function updateCardInMessages(updated: components['schemas']['Card']): void {
  messages.value = messages.value.map((m) =>
    m.card && m.card.id === updated.id ? { ...m, card: updated } : m,
  )
}

async function confirmCard(cardId: string): Promise<void> {
  if (!thread.value || !canWriteChat.value) return
  cardBusyId.value = cardId
  const nextErrors = { ...cardErrors.value }
  delete nextErrors[cardId]
  cardErrors.value = nextErrors

  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', {
      params: {
        path: { thread_id: thread.value.id, card_id: cardId },
        header: { 'Idempotency-Key': newIdempotencyKey('crd') },
      },
    })
    if (response.status === 409) {
      const conflict = err as
        { code?: string; confirmed_by?: Principal; detail?: string } | undefined
      if (conflict?.code === 'card_already_confirmed') {
        const who = principalName(conflict.confirmed_by ?? null)
        cardErrors.value = {
          ...cardErrors.value,
          [cardId]: `Already confirmed by ${who}`,
        }
        return
      }
      cardErrors.value = {
        ...cardErrors.value,
        [cardId]: conflict?.detail ?? 'Could not confirm card',
      }
      return
    }
    if (!response.ok || !data) {
      cardErrors.value = {
        ...cardErrors.value,
        [cardId]: err?.detail ?? err?.title ?? 'Could not confirm card',
      }
      return
    }
    updateCardInMessages(data.card)
    if (data.run) {
      run.value = data.run
      thread.value = { ...thread.value, run_id: data.run.id }
    }
    shell.notifyWorkChanged()
    ui.toast('Confirmed', 'done')
  } finally {
    cardBusyId.value = null
  }
}

async function cancelCard(cardId: string): Promise<void> {
  if (!thread.value || !canWriteChat.value) return
  cardBusyId.value = cardId
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', {
      params: {
        path: { thread_id: thread.value.id, card_id: cardId },
      },
    })
    if (!response.ok || !data) {
      cardErrors.value = {
        ...cardErrors.value,
        [cardId]: err?.detail ?? err?.title ?? 'Could not dismiss card',
      }
      return
    }
    updateCardInMessages(data)
    ui.toast('Card dismissed', 'done')
  } finally {
    cardBusyId.value = null
  }
}

async function answerDecision(payload: {
  decisionId: string
  version: number
  outcome: string
  text?: string
  thawTests?: boolean
}): Promise<void> {
  decisionBusyId.value = payload.decisionId
  try {
    const {
      data,
      response,
      error: err,
    } = await controlPlane.POST('/decisions/{decision_id}/answer', {
      params: {
        path: { decision_id: payload.decisionId },
        header: { 'Idempotency-Key': newIdempotencyKey('dec') },
      },
      body: {
        decision_version: payload.version,
        outcome: payload.outcome,
        text: payload.text,
        thaw_tests: payload.thawTests ?? false,
      },
    })
    if (!response.ok || !data) {
      decisionErrors.value = {
        ...decisionErrors.value,
        [payload.decisionId]: err?.detail ?? err?.title ?? 'Could not submit decision',
      }
      return
    }
    decisions.value = decisions.value.filter((d) => d.id !== payload.decisionId)
    shell.notifyDecisionsChanged()
    ui.toast('Decision recorded', 'done')
  } finally {
    decisionBusyId.value = null
  }
}

function openRunGraph(): void {
  if (!run.value) return
  void router.push(`/runs/${run.value.id}`)
}

onMounted(() => {
  if (activeThreadId.value) {
    void loadThread(activeThreadId.value)
  }
})

watch(
  () => [activeThreadId.value, shell.chatVersion, shell.decisionVersion],
  ([id]) => {
    if (typeof id === 'string' && id.length > 0) {
      void loadThread(id)
    } else {
      thread.value = null
      messages.value = []
      run.value = null
      decisions.value = []
    }
  },
)
</script>

<template>
  <section class="chat-view" :class="{ 'chat-compact': compact }" data-testid="p7-chat-view">
    <div v-if="!activeThreadId" class="chat-empty-start" data-testid="chat-empty-start">
      <h1>Start a new chat</h1>
      <p class="chat-muted">
        Describe what you want to build. Kroker proposes a typed card before anything runs.
      </p>
      <form v-if="canWriteChat" class="chat-new-form" @submit.prevent="createNewThread">
        <textarea
          v-model="newChatText"
          class="chat-input"
          rows="3"
          placeholder="What should Kroker help with?"
          data-testid="chat-new-input"
        />
        <p v-if="newChatError" class="chat-error">{{ newChatError }}</p>
        <button
          type="submit"
          class="btn-primary"
          data-testid="chat-new-submit"
          :disabled="creatingChat"
        >
          Start chat
        </button>
      </form>
    </div>

    <div v-else-if="loading && !thread" class="chat-state">Loading chat…</div>
    <div v-else-if="error" class="chat-state chat-error" data-testid="chat-error">
      {{ error }}
    </div>

    <div v-else-if="thread" class="chat-layout">
      <div class="chat-main">
        <header class="chat-header" data-testid="chat-header">
          <div class="chat-header-left">
            <h1 class="chat-title" data-testid="chat-title">
              {{ decodeClassB(thread.title ?? 'Untitled chat') }}
            </h1>
            <span class="chat-visibility-chip" data-testid="chat-visibility-chip">
              {{ thread.visibility === 'project' ? 'Project' : 'Only people here' }}
            </span>
          </div>
          <div class="chat-header-actions">
            <span class="chat-participants-count">
              {{ thread.participants.length }}
              {{ thread.participants.length === 1 ? 'person' : 'people' }}
            </span>
            <button
              type="button"
              class="btn-secondary"
              data-testid="chat-pin-btn"
              @click="togglePin"
            >
              {{ isPinned ? 'Unpin' : 'Pin' }}
            </button>
          </div>
        </header>

        <div class="chat-messages" data-testid="chat-messages">
          <div
            v-for="msg in messages"
            :key="msg.id"
            class="chat-message"
            :class="`msg-${msg.kind}`"
            data-testid="chat-message"
          >
            <template v-if="msg.kind === 'system'">
              <div class="msg-system-line">{{ decodeClassB(msg.text) }}</div>
            </template>

            <template v-else-if="msg.kind === 'card' && msg.card">
              <ChatCard
                :card="msg.card"
                :can-confirm="canWriteChat"
                :busy="cardBusyId === msg.card.id"
                :error-message="cardErrors[msg.card.id] ?? null"
                @confirm="confirmCard"
                @cancel="cancelCard"
              />
            </template>

            <template v-else>
              <div class="msg-head">
                <PrincipalAvatar
                  :kind="avatarKind(msg.principal)"
                  :name="principalName(msg.principal)"
                />
                <span v-if="msg.kind === 'agent' && msg.agent" class="msg-agent-meta">
                  {{ msg.agent.agent ?? principalName(msg.principal) }} ·
                  {{ msg.agent.harness ?? 'harness' }} · {{ msg.agent.task ?? 'task' }}
                </span>
                <span class="msg-time">{{ msg.created_at }}</span>
              </div>
              <p class="msg-body">{{ decodeClassB(msg.text) }}</p>
              <ChatCard
                v-if="msg.card"
                :card="msg.card"
                :can-confirm="canWriteChat"
                :busy="cardBusyId === msg.card.id"
                :error-message="cardErrors[msg.card.id] ?? null"
                @confirm="confirmCard"
                @cancel="cancelCard"
              />
            </template>
          </div>

          <div v-if="openDecisions.length > 0" class="chat-decisions" data-testid="chat-decisions">
            <P7DecisionCard
              v-for="decision in openDecisions"
              :key="decision.id"
              :decision="decision"
              :can-judge="auth.canJudge"
              :busy="decisionBusyId === decision.id"
              :error="decisionErrors[decision.id] ?? null"
              @answer="answerDecision"
            />
          </div>
        </div>

        <form
          v-if="canWriteChat"
          class="chat-composer"
          data-testid="chat-composer"
          @submit.prevent="sendMessage"
        >
          <textarea
            v-model="composerText"
            class="chat-input"
            rows="2"
            placeholder="Message Kroker…"
            data-testid="chat-composer-input"
          />
          <div class="chat-composer-footer">
            <span v-if="composerError" class="chat-error" data-testid="chat-composer-error">
              {{ composerError }}
            </span>
            <span v-else class="chat-muted">
              {{ composerText.length }} / {{ MAX_MESSAGE_CHARS }}
            </span>
            <button
              type="submit"
              class="btn-primary"
              data-testid="chat-composer-send"
              :disabled="sending"
            >
              Send
            </button>
          </div>
        </form>
      </div>

      <ChatRightPanel
        v-if="!compact"
        :thread="thread"
        :run="run"
        :can-write-chat="canWriteChat"
        :show-add-person="showAddPerson"
        :available-people="availablePeople"
        @open-graph="openRunGraph"
        @toggle-add-person="openAddPerson"
        @add-participant="addParticipant"
        @remove-participant="removeParticipant"
        @set-visibility="setVisibility"
      />
    </div>
  </section>
</template>

<style scoped>
.chat-view {
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: var(--space-4);
  box-sizing: border-box;
}

.chat-compact {
  padding: var(--space-3);
}

.chat-empty-start {
  max-width: 560px;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.chat-new-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.chat-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 290px;
  gap: var(--space-4);
  height: 100%;
  min-height: 0;
}

.chat-compact .chat-layout {
  grid-template-columns: minmax(0, 1fr);
}

.chat-main {
  display: flex;
  flex-direction: column;
  min-height: 0;
  gap: var(--space-3);
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-3);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--line);
}

.chat-header-left,
.chat-header-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.chat-title {
  margin: 0;
  font-size: var(--text-lg);
  color: var(--ink-primary);
}

.chat-visibility-chip {
  padding: 2px var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.chat-participants-count,
.chat-muted,
.chat-state {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  margin: 0;
}

.chat-error {
  font-size: var(--text-xs);
  color: var(--status-failed);
  margin: 0;
}

.chat-messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.chat-message {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.msg-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.msg-agent-meta,
.msg-time {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.msg-body {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-primary);
  white-space: pre-wrap;
}

.msg-system-line {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  padding: var(--space-1) 0;
}

.chat-decisions {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.chat-composer {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding-top: var(--space-2);
  border-top: 1px solid var(--line);
}

.chat-input {
  width: 100%;
  box-sizing: border-box;
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  resize: vertical;
}

.chat-composer-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.chat-right-panel {
  border-left: 1px solid var(--line);
  padding-left: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  overflow-y: auto;
}

.panel-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.panel-head-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.panel-heading {
  margin: 0;
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
}

.run-meta-list {
  margin: 0;
  display: grid;
  gap: var(--space-1);
}

.run-meta-list > div {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
}

.run-meta-list dt {
  color: var(--ink-secondary);
}

.run-meta-list dd {
  margin: 0;
  color: var(--ink-primary);
}

.mono {
  font-family: var(--font-mono);
}

.people-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.person-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.add-person-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.visibility-options {
  display: flex;
  gap: var(--space-2);
}

.vis-btn,
.btn-primary,
.btn-secondary,
.btn-ghost {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  cursor: pointer;
  border: 1px solid var(--line);
}

.vis-btn {
  background: var(--ground-raised);
  color: var(--ink-secondary);
}

.vis-btn.active {
  border-color: var(--accent);
  color: var(--ink-primary);
}

.btn-primary {
  background: var(--accent);
  color: var(--ink-on-accent);
  border-color: var(--accent);
}

.btn-secondary {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.btn-ghost {
  background: transparent;
  border-color: transparent;
  color: var(--ink-secondary);
}
</style>
