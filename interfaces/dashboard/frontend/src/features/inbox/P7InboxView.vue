<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { SegmentedControl, type SegmentOption } from '@kroker/ui'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { resolveOpenEnum } from '../../shared/openEnum'
import { ageSince } from '../../shared/age'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'

type Decision = components['schemas']['Decision']
type Proposal = components['schemas']['Proposal']

const VERDICT_LABELS: Readonly<Record<string, string>> = {
  helped: 'helped',
  hurt: 'hurt',
  no_observed_effect: 'no observed effect',
  confounded: 'confounded',
}

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()
const router = useRouter()

type Tab = 'for_me' | 'my_projects'

const activeTab = ref<Tab>('for_me')
// Both lists are read on every load so the tabs can count them; the pane
// shows the active tab's (T1601).
const lists = ref<Record<Tab, Decision[]>>({ for_me: [], my_projects: [] })
const decisions = computed(() => lists.value[activeTab.value])
const proposals = ref<Proposal[]>([])
const selectedKind = ref<'decision' | 'proposal' | null>(null)
const selectedId = ref<string | null>(null)
const loading = ref(false)
const loadError = ref<string | null>(null)
const actionBusy = ref(false)
const actionError = ref<string | null>(null)
const lateNotice = ref<string | null>(null)

const selectedDecision = computed(() =>
  selectedKind.value === 'decision'
    ? (decisions.value.find((d) => d.id === selectedId.value) ?? null)
    : null,
)

const selectedProposal = computed(() =>
  selectedKind.value === 'proposal'
    ? (proposals.value.find((p) => p.id === selectedId.value) ?? null)
    : null,
)

// The For me count is the sidebar badge's own number (FR-DEC-031); the My
// projects count is the rows that list loaded.
const tabs = computed<SegmentOption[]>(() => [
  { value: 'for_me', label: 'For me', count: shell.inboxForMeCount },
  { value: 'my_projects', label: 'My projects', count: lists.value.my_projects.length },
])

function onSelectTab(value: string): void {
  if (value === 'for_me' || value === 'my_projects') selectTab(value)
}

// "<project> · <work item>", or the run when the decision names no work item.
function whereOf(decision: Decision): string {
  return `${decision.project.name} · ${decision.work_item ?? decision.run_id}`
}

// On My projects a row also says who the decision waits on (FR-DEC-002).
function waitingOf(decision: Decision): string {
  if (activeTab.value !== 'my_projects') return ''
  const names = decision.waiting_on.map((w) => w.display_name ?? w.id)
  return names.length > 0
    ? ` · waiting on ${names.join(', ')}`
    : ` · no one holds ${decision.routed_role}`
}

function proposalTitle(proposal: Proposal): string {
  const firstLine = decodeClassB(proposal.proposed).split('\n')[0]?.trim()
  return firstLine || proposal.definition_change
}

function proposalStateLabel(proposal: Proposal): string {
  if (proposal.state === 'not_measured') return 'Not measured yet'
  if (proposal.state === 'measuring') return 'Measuring…'
  if (proposal.state === 'measured') {
    const verdict = proposal.verdict
      ? resolveOpenEnum(proposal.verdict, VERDICT_LABELS).label
      : 'done'
    return `Measured · ${verdict}`
  }
  if (proposal.state === 'applied') {
    return `Applied · ${proposal.applied_version ?? 'new version'}`
  }
  return 'Dismissed'
}

function nextKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2)}`
}

async function loadData(): Promise<void> {
  loading.value = true
  loadError.value = null
  const project = auth.selectedProjectId ?? undefined
  try {
    const decisionQuery = (tab: Tab) => ({ tab, ...(project ? { project } : {}) })
    const [forMeRes, projectsRes, propRes] = await Promise.all([
      controlPlane.GET('/decisions', { params: { query: decisionQuery('for_me') } }),
      controlPlane.GET('/decisions', { params: { query: decisionQuery('my_projects') } }),
      controlPlane.GET('/proposals', {
        params: { query: project ? { project } : {} },
      }),
    ])

    if (!forMeRes.response.ok || !forMeRes.data || !projectsRes.response.ok || !projectsRes.data) {
      loadError.value = 'Could not load decisions.'
    } else {
      lists.value = { for_me: forMeRes.data.items, my_projects: projectsRes.data.items }
    }

    if (propRes.response.ok && propRes.data) {
      proposals.value = propRes.data.items
    }

    if (
      selectedKind.value === 'decision' &&
      !decisions.value.some((d) => d.id === selectedId.value)
    ) {
      selectedKind.value = null
      selectedId.value = null
    }
    if (
      selectedKind.value === 'proposal' &&
      !proposals.value.some((p) => p.id === selectedId.value)
    ) {
      selectedKind.value = null
      selectedId.value = null
    }
    if (!selectedId.value) {
      if (decisions.value.length > 0) {
        selectedKind.value = 'decision'
        selectedId.value = decisions.value[0].id
      } else if (proposals.value.length > 0) {
        selectedKind.value = 'proposal'
        selectedId.value = proposals.value[0].id
      }
    }
  } catch {
    loadError.value = 'Could not load Inbox.'
  } finally {
    loading.value = false
  }
}

function selectTab(tab: 'for_me' | 'my_projects'): void {
  if (activeTab.value === tab) return
  activeTab.value = tab
  selectedKind.value = null
  selectedId.value = null
  actionError.value = null
  lateNotice.value = null
  void loadData()
}

function selectDecision(id: string): void {
  selectedKind.value = 'decision'
  selectedId.value = id
  actionError.value = null
  lateNotice.value = null
}

function selectProposal(id: string): void {
  selectedKind.value = 'proposal'
  selectedId.value = id
  actionError.value = null
  lateNotice.value = null
}

async function handleAnswer(payload: {
  decisionId: string
  version: number
  outcome: string
  text?: string
  thawTests?: boolean
}): Promise<void> {
  if (!auth.canJudge) return
  actionBusy.value = true
  actionError.value = null
  lateNotice.value = null
  try {
    const res = await controlPlane.POST('/decisions/{decision_id}/answer', {
      params: {
        path: { decision_id: payload.decisionId },
        header: { 'Idempotency-Key': nextKey('dec') },
      },
      body: {
        decision_version: payload.version,
        outcome: payload.outcome,
        ...(payload.text ? { text: payload.text } : {}),
        thaw_tests: payload.thawTests ?? false,
      },
    })

    if (res.response.ok && res.data) {
      if (res.data.result === 'won') {
        ui.toast(`Decided · ${res.data.winner.outcome}`, 'done')
        await Promise.all([
          loadData(),
          shell.refresh(auth.visibleProjectIds, auth.selectedProjectId),
        ])
      } else {
        const winnerName = res.data.winner.principal.display_name ?? res.data.winner.principal.id
        lateNotice.value = `Already decided by ${winnerName} · ${res.data.winner.outcome}`
        await Promise.all([
          loadData(),
          shell.refresh(auth.visibleProjectIds, auth.selectedProjectId),
        ])
      }
      return
    }

    const problem = res.error as { detail?: string } | undefined
    if (res.response.status === 409) {
      actionError.value = problem?.detail ?? 'This decision was already closed or superseded.'
      await loadData()
      return
    }

    actionError.value = problem?.detail ?? 'Could not record decision.'
    ui.toast(actionError.value, 'failed')
  } finally {
    actionBusy.value = false
  }
}

async function measureProposal(proposalId: string): Promise<void> {
  if (!auth.canJudge) return
  actionBusy.value = true
  actionError.value = null
  try {
    const res = await controlPlane.POST('/proposals/{proposal_id}/measure', {
      params: {
        path: { proposal_id: proposalId },
        header: { 'Idempotency-Key': nextKey('prp_measure') },
      },
    })
    if (res.response.ok && res.data) {
      proposals.value = proposals.value.map((p) => (p.id === proposalId ? res.data! : p))
      ui.toast('Measurement started', 'done')
      return
    }
    const problem = res.error as { detail?: string } | undefined
    actionError.value = problem?.detail ?? 'Could not start measurement.'
  } finally {
    actionBusy.value = false
  }
}

async function applyProposal(proposalId: string): Promise<void> {
  if (!auth.canJudge) return
  actionBusy.value = true
  actionError.value = null
  try {
    const res = await controlPlane.POST('/proposals/{proposal_id}/apply', {
      params: {
        path: { proposal_id: proposalId },
        header: { 'Idempotency-Key': nextKey('prp_apply') },
      },
    })
    if (res.response.ok && res.data) {
      proposals.value = proposals.value.map((p) => (p.id === proposalId ? res.data! : p))
      ui.toast(`Applied · ${res.data.applied_version ?? 'new version'}`, 'done')
      return
    }
    const problem = res.error as { detail?: string } | undefined
    actionError.value = problem?.detail ?? 'Could not apply proposal.'
  } finally {
    actionBusy.value = false
  }
}

async function dismissProposal(proposalId: string): Promise<void> {
  if (!auth.canJudge) return
  actionBusy.value = true
  actionError.value = null
  try {
    const res = await controlPlane.POST('/proposals/{proposal_id}/dismiss', {
      params: { path: { proposal_id: proposalId } },
    })
    if (res.response.ok && res.data) {
      proposals.value = proposals.value.map((p) => (p.id === proposalId ? res.data! : p))
      ui.toast('Proposal dismissed', 'done')
      return
    }
    const problem = res.error as { detail?: string } | undefined
    actionError.value = problem?.detail ?? 'Could not dismiss proposal.'
  } finally {
    actionBusy.value = false
  }
}

function openChat(threadId: string): void {
  void router.push(`/chat/${threadId}`)
}

watch(
  () => [auth.selectedProjectId, shell.decisionVersion],
  () => {
    void loadData()
  },
)

onMounted(() => {
  void loadData()
})
</script>

<template>
  <section class="p7-inbox" data-testid="p7-inbox-view">
    <div
      v-if="loading && decisions.length === 0 && proposals.length === 0"
      class="state inbox-state"
    >
      Loading Inbox…
    </div>
    <div v-else-if="loadError" class="state error inbox-state" data-testid="inbox-load-error">
      {{ loadError }}
    </div>

    <div v-else class="inbox-panes">
      <aside class="list-pane" data-testid="inbox-list-pane">
        <h1 class="inbox-title" data-testid="inbox-title">Inbox</h1>
        <p class="inbox-subtitle" data-testid="inbox-subtitle">
          Decisions that wait on you. The same card is in the task's chat.
        </p>
        <SegmentedControl
          class="inbox-tabs"
          :options="tabs"
          :model-value="activeTab"
          label="Inbox lists"
          @update:model-value="onSelectTab"
        />

        <div v-if="decisions.length === 0" class="inbox-empty" data-testid="inbox-decisions-empty">
          Nothing waiting on you.
        </div>
        <ul v-else class="inbox-list" data-testid="inbox-decision-list">
          <li v-for="decision in decisions" :key="decision.id">
            <button
              type="button"
              class="inbox-row"
              :class="{
                'is-selected': selectedKind === 'decision' && selectedId === decision.id,
              }"
              :data-testid="`inbox-decision-row-${decision.id}`"
              @click="selectDecision(decision.id)"
            >
              <span class="row-head">
                <span class="row-kind" data-testid="inbox-row-kind">{{ decision.label }}</span>
                <span class="row-grow"></span>
                <span class="row-age" data-testid="inbox-row-age">{{
                  ageSince(decision.opened_at)
                }}</span>
              </span>
              <span class="row-title" data-testid="inbox-row-title">{{
                decodeClassB(decision.title)
              }}</span>
              <span class="row-where" data-testid="inbox-row-where"
                >{{ whereOf(decision)
                }}<span
                  v-if="waitingOf(decision)"
                  class="row-waiting"
                  data-testid="inbox-row-waiting"
                  >{{ waitingOf(decision) }}</span
                ></span
              >
            </button>
          </li>
        </ul>

        <section
          v-if="proposals.length > 0"
          class="proposals-section"
          data-testid="inbox-proposals-section"
        >
          <header class="proposals-header">
            <h2 data-testid="inbox-proposals-title">Proposals</h2>
            <p data-testid="inbox-proposals-note">
              ideas to improve the factory · nothing changes until you apply
            </p>
          </header>
          <ul class="inbox-list" data-testid="inbox-proposal-list">
            <li v-for="proposal in proposals" :key="proposal.id">
              <button
                type="button"
                class="inbox-row"
                :class="{
                  'is-selected': selectedKind === 'proposal' && selectedId === proposal.id,
                }"
                :data-testid="`inbox-proposal-row-${proposal.id}`"
                @click="selectProposal(proposal.id)"
              >
                <span class="row-title" data-testid="inbox-row-title">{{
                  proposalTitle(proposal)
                }}</span>
                <span class="row-state" data-testid="inbox-row-state">{{
                  proposalStateLabel(proposal)
                }}</span>
              </button>
            </li>
          </ul>
        </section>
      </aside>

      <div class="detail-pane" data-testid="inbox-detail-pane">
        <P7DecisionCard
          v-if="selectedDecision"
          :decision="selectedDecision"
          :can-judge="auth.canJudge"
          :busy="actionBusy"
          :error="actionError"
          :late-notice="lateNotice"
          @answer="handleAnswer"
          @open-chat="openChat"
        />

        <article
          v-else-if="selectedProposal"
          class="proposal-detail"
          data-testid="inbox-proposal-detail"
        >
          <header class="proposal-detail-header">
            <span class="row-kind">{{ selectedProposal.definition_change }}</span>
            <span class="row-project">{{ proposalStateLabel(selectedProposal) }}</span>
          </header>
          <h2 class="proposal-heading">{{ proposalTitle(selectedProposal) }}</h2>

          <div v-if="actionError" class="error-banner" data-testid="proposal-error">
            {{ actionError }}
          </div>

          <dl class="proposal-fields">
            <dt>Now</dt>
            <dd data-testid="proposal-now">{{ decodeClassB(selectedProposal.now) }}</dd>
            <dt>Proposed</dt>
            <dd data-testid="proposal-proposed">{{ decodeClassB(selectedProposal.proposed) }}</dd>
            <dt>Why</dt>
            <dd data-testid="proposal-why">{{ decodeClassB(selectedProposal.why) }}</dd>
          </dl>

          <div
            v-if="selectedProposal.metrics.length > 0"
            class="metrics-block"
            data-testid="proposal-metrics"
          >
            <h3>Benchmark comparison</h3>
            <table class="metrics-table">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Before</th>
                  <th>After</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="m in selectedProposal.metrics" :key="m.metric">
                  <td>{{ m.metric }}</td>
                  <td>{{ m.before ?? '—' }}</td>
                  <td>{{ m.after ?? '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div
            v-if="
              auth.canJudge &&
              (selectedProposal.state === 'not_measured' || selectedProposal.state === 'measured')
            "
            class="proposal-actions"
            data-testid="proposal-actions"
          >
            <button
              v-if="selectedProposal.state === 'not_measured'"
              type="button"
              class="action-btn primary"
              data-testid="proposal-measure-btn"
              :disabled="actionBusy"
              @click="measureProposal(selectedProposal.id)"
            >
              Measure on benchmark
            </button>
            <button
              v-if="selectedProposal.state === 'measured'"
              type="button"
              class="action-btn primary"
              data-testid="proposal-apply-btn"
              :disabled="actionBusy"
              @click="applyProposal(selectedProposal.id)"
            >
              Apply as new version
            </button>
            <button
              type="button"
              class="action-btn"
              data-testid="proposal-dismiss-btn"
              :disabled="actionBusy"
              @click="dismissProposal(selectedProposal.id)"
            >
              Dismiss
            </button>
          </div>
        </article>

        <div v-else class="empty-state">Select a decision or proposal to inspect it.</div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.p7-inbox {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  color: var(--ink-primary);
}

.inbox-state {
  padding: var(--space-5);
}

/* the two panes fill the main area and each scrolls on its own (P:2023) */
.inbox-panes {
  flex: 1;
  min-height: 0;
  display: flex;
}

.list-pane {
  flex: none;
  width: 460px;
  overflow: auto;
  padding: 28px 24px 40px;
  border-right: 1px solid var(--line);
}

.inbox-title {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}

.inbox-subtitle {
  margin: 6px 0 20px;
  font-size: var(--text-13-5);
  color: var(--ink-secondary);
}

.inbox-tabs {
  display: flex;
  margin-bottom: 12px;
}

.inbox-tabs :deep(.cmp-segmented-control) {
  flex: 1;
  display: flex;
}

.inbox-tabs :deep(.segment) {
  flex: 1;
  justify-content: center;
}

.inbox-empty {
  padding: 16px;
  border-radius: var(--radius-10);
  border: 1px dashed var(--line);
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.inbox-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.inbox-row {
  width: 100%;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: transparent;
  color: var(--ink-primary);
  font-family: inherit;
  cursor: pointer;
}

.inbox-row.is-selected {
  border-color: var(--status-waiting);
  background: var(--status-waiting-tint);
}

.row-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
}

.row-kind {
  padding: 2px 7px;
  border-radius: var(--radius-5);
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-weight: 600;
}

.row-grow {
  flex: 1;
}

.row-age {
  color: var(--ink-muted);
}

.row-title {
  font-size: var(--text-14);
  font-weight: 500;
  line-height: 1.35;
}

.row-where,
.row-state {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.row-where {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.proposals-header {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 22px 2px 4px;
}

.proposals-header h2 {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 600;
}

.proposals-header p {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.empty-state {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.detail-pane {
  flex: 1;
  min-width: 0;
  overflow: auto;
  padding: 28px 36px 40px;
  background: var(--ground-shell);
}

.proposal-detail {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
}

.proposal-detail-header {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.proposal-heading {
  margin: 0;
  font-size: var(--text-md);
}

.proposal-fields {
  display: grid;
  grid-template-columns: 90px 1fr;
  gap: var(--space-2) var(--space-3);
  margin: 0;
  font-size: var(--text-sm);
}

.proposal-fields dt {
  color: var(--ink-secondary);
  font-weight: 500;
}

.proposal-fields dd {
  margin: 0;
  white-space: pre-wrap;
}

.metrics-block h3 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
}

.metrics-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}

.metrics-table th,
.metrics-table td {
  padding: var(--space-1) var(--space-2);
  border-bottom: 1px solid var(--line);
  text-align: left;
}

.proposal-actions {
  display: flex;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.action-btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}

.action-btn.primary {
  border-color: var(--ink-primary);
  color: var(--ink-primary);
}

.empty-state,
.state {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.error-banner,
.state.error {
  color: var(--status-failed);
}
</style>
