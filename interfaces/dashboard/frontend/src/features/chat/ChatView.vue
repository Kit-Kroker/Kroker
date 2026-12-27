<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import ChatCard from './ChatCard.vue'
import ChatComposer from './ChatComposer.vue'
import ChatDecisionCard from './ChatDecisionCard.vue'
import ChatHeader from './ChatHeader.vue'
import ChatMessage from './ChatMessage.vue'
import { markName } from './principalMark'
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

const composer = ref<InstanceType<typeof ChatComposer> | null>(null)
const composerError = ref<string | null>(null)
const sending = ref(false)

const newChatText = ref('')
const newChatInput = ref<HTMLTextAreaElement | null>(null)
// with no thread yet, the dock's message input is this one
watch(newChatInput, (el) => {
  if (props.compact) el?.focus()
})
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

// T1504 (v14 §2.2): messages and decisions share one timeline. A decision
// is a Kroker message at the time it opened, and after an answer it stays
// in the thread and says who decided.
type ThreadItem =
  | { at: number; order: number; kind: 'message'; message: Message }
  | { at: number; order: number; kind: 'decision'; decision: Decision }

// A decision answered in this thread stays decided here until the wire
// itself reports it closed: the first answer on any surface wins, and a
// refetch that still lists it as open must not reopen it.
const answeredHere = ref<Record<string, Decision>>({})
let loadedThreadId: string | null = null

function mergeAnsweredHere(items: Decision[]): Decision[] {
  const merged = items.map((decision) => {
    const local = answeredHere.value[decision.id]
    return local && decision.state === 'open' ? local : decision
  })
  for (const [id, local] of Object.entries(answeredHere.value)) {
    if (!merged.some((decision) => decision.id === id)) merged.push(local)
  }
  return merged
}

const timeline = computed<ThreadItem[]>(() => {
  const stamp = (iso: string): number => {
    const at = Date.parse(iso)
    return Number.isNaN(at) ? 0 : at
  }
  const items: ThreadItem[] = [
    ...messages.value.map((message, order) => ({
      at: stamp(message.created_at),
      order,
      kind: 'message' as const,
      message,
    })),
    ...decisions.value.map((decision, order) => ({
      at: stamp(decision.opened_at),
      order,
      kind: 'decision' as const,
      decision,
    })),
  ]
  // at the same minute a message comes before a decision, then wire order
  const rank = (item: ThreadItem): number => (item.kind === 'message' ? 0 : 1)
  return items.sort((a, b) => a.at - b.at || rank(a) - rank(b) || a.order - b.order)
})

function itemKey(item: ThreadItem): string {
  return item.kind === 'message' ? item.message.id : `decision-${item.decision.id}`
}

// The message a decision rides in: Kroker, no text, stamped with opened_at.
function decisionMessage(decision: Decision): Message {
  return {
    id: `decision-${decision.id}`,
    thread_id: thread.value?.id ?? '',
    kind: 'kroker',
    principal: null,
    text: '',
    created_at: decision.opened_at,
  }
}

const projectName = computed(
  () => auth.projects.find((p) => p.project.id === thread.value?.project_id)?.project.name ?? '',
)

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
    // roles in the right panel need the people; do not hold the thread for them
    void loadPeople()
    if (loadedThreadId !== threadRes.data.id) {
      answeredHere.value = {}
      loadedThreadId = threadRes.data.id
    }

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
      decisions.value =
        decRes.response.ok && decRes.data ? mergeAnsweredHere(decRes.data.items) : []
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
  if (showAddPerson.value) await loadPeople()
}

// The project's people, read for the roles in the right panel (T1505).
async function loadPeople(): Promise<void> {
  if (people.value.length > 0) return
  const { data, response } = await controlPlane.GET('/people')
  if (response.ok && data) {
    people.value = data.items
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

async function sendMessage(raw: string): Promise<void> {
  if (!thread.value || !canWriteChat.value) return
  const text = raw.trim()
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
    composer.value?.clear()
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
        const who = conflict.confirmed_by ? markName(conflict.confirmed_by) : 'System'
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
    // The card stays in the thread with the winning record.
    const decided = decisions.value.find((d) => d.id === payload.decisionId)
    if (decided) {
      const closed: Decision = { ...decided, state: 'closed', answered: data.winner }
      answeredHere.value = { ...answeredHere.value, [closed.id]: closed }
      decisions.value = decisions.value.map((d) => (d.id === closed.id ? closed : d))
    }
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
          ref="newChatInput"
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

    <StateNote kind="loading" v-else-if="loading && !thread" class="chat-state"
      >Loading chat…</StateNote
    >
    <StateNote kind="error" v-else-if="error" class="chat-state" data-testid="chat-error">
      {{ error }}
    </StateNote>

    <div v-else-if="thread" class="chat-layout">
      <div class="chat-main">
        <!-- in the dock the slim dock header carries the title (T1506) -->
        <ChatHeader
          v-if="!compact"
          :title="decodeClassB(thread.title ?? 'Untitled chat')"
          :visibility="thread.visibility"
          :project-name="projectName"
          :pinned="isPinned"
          :members="thread.participants.map((p) => p.person)"
          :mode="run && run.id === thread.run_id ? run.mode : undefined"
          @pin="togglePin"
        />

        <div class="chat-column">
          <div class="chat-messages" data-testid="chat-messages">
            <div v-if="timeline.length === 0" class="chat-nothing" data-testid="chat-nothing">
              Nothing here yet. Ask Kroker or describe work to start.
            </div>
            <template v-for="item in timeline" :key="itemKey(item)">
              <ChatMessage v-if="item.kind === 'message'" :message="item.message">
                <ChatCard
                  v-if="item.message.card"
                  :card="item.message.card"
                  :can-confirm="canWriteChat"
                  :busy="cardBusyId === item.message.card.id"
                  :error-message="cardErrors[item.message.card.id] ?? null"
                  @confirm="confirmCard"
                  @cancel="cancelCard"
                />
              </ChatMessage>
              <ChatMessage v-else :message="decisionMessage(item.decision)">
                <ChatDecisionCard
                  :decision="item.decision"
                  :can-judge="auth.canJudge"
                  :busy="decisionBusyId === item.decision.id"
                  :error="decisionErrors[item.decision.id] ?? null"
                  @answer="answerDecision"
                />
              </ChatMessage>
            </template>
          </div>

          <ChatComposer
            v-if="canWriteChat"
            ref="composer"
            :take-focus="compact"
            :sending="sending"
            :error="composerError"
            @send="sendMessage"
            @empty="composerError = 'Write a message before sending.'"
          />
        </div>
      </div>

      <ChatRightPanel
        v-if="!compact"
        :thread="thread"
        :run="run"
        :can-write-chat="canWriteChat"
        :show-add-person="showAddPerson"
        :available-people="availablePeople"
        :people="people"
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
  box-sizing: border-box;
}

.chat-empty-start {
  padding: var(--space-4);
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
  grid-template-columns: minmax(0, 1fr) 340px;
  height: 100%;
  min-height: 0;
}

.chat-compact .chat-layout {
  grid-template-columns: minmax(0, 1fr);
}

/* the dock pads the thread and the composer itself (T1506; P:2532, P:2575) */
.chat-compact .chat-messages {
  padding: 16px 16px 8px;
}

.chat-compact :deep(.composer) {
  padding: 8px 14px 14px;
}

.chat-main {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chat-column {
  flex: 1;
  min-height: 0;
  width: 100%;
  max-width: 840px;
  align-self: center;
  display: flex;
  flex-direction: column;
}

.chat-messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 24px 8px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.chat-nothing {
  margin: auto;
  text-align: center;
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.chat-state {
  padding: var(--space-4);
}

.chat-muted {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  margin: 0;
}

.chat-error {
  font-size: var(--text-xs);
  color: var(--status-failed);
  margin: 0;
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
  color: var(--ink-inverse);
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
