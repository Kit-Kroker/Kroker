<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { resolveOpenEnum } from '../../shared/openEnum'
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

const activeTab = ref<'for_me' | 'my_projects'>('for_me')
const decisions = ref<Decision[]>([])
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
    const [decRes, propRes] = await Promise.all([
      controlPlane.GET('/decisions', {
        params: { query: { tab: activeTab.value, ...(project ? { project } : {}) } },
      }),
      controlPlane.GET('/proposals', {
        params: { query: project ? { project } : {} },
      }),
    ])

    if (!decRes.response.ok || !decRes.data) {
      loadError.value = 'Could not load decisions.'
    } else {
      decisions.value = decRes.data.items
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
    <header class="inbox-header">
      <div>
        <h1 class="heading">Inbox</h1>
        <p class="subtitle">Decisions that wait on you. The same card is in the task's chat.</p>
      </div>
      <div class="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :class="{ active: activeTab === 'for_me' }"
          :aria-selected="activeTab === 'for_me'"
          data-testid="inbox-tab-for-me"
          @click="selectTab('for_me')"
        >
          For me
        </button>
        <button
          type="button"
          role="tab"
          class="tab-btn"
          :class="{ active: activeTab === 'my_projects' }"
          :aria-selected="activeTab === 'my_projects'"
          data-testid="inbox-tab-my-projects"
          @click="selectTab('my_projects')"
        >
          My projects
        </button>
      </div>
    </header>

    <div v-if="loading && decisions.length === 0 && proposals.length === 0" class="state">
      Loading Inbox…
    </div>
    <div v-else-if="loadError" class="state error" data-testid="inbox-load-error">
      {{ loadError }}
    </div>

    <div v-else class="inbox-panes">
      <div class="list-pane">
        <div v-if="decisions.length === 0" class="empty-state" data-testid="inbox-decisions-empty">
          {{
            activeTab === 'for_me'
              ? 'Nothing waiting on you.'
              : 'No open decisions in your projects.'
          }}
        </div>

        <ul v-else class="item-list" data-testid="inbox-decision-list">
          <li v-for="decision in decisions" :key="decision.id">
            <button
              type="button"
              class="list-row"
              :class="{ selected: selectedKind === 'decision' && selectedId === decision.id }"
              :data-testid="`inbox-decision-row-${decision.id}`"
              @click="selectDecision(decision.id)"
            >
              <span class="row-top">
                <span class="row-kind">{{ decision.label }}</span>
                <span class="row-project">{{ decision.project.name }}</span>
              </span>
              <span class="row-title">{{ decodeClassB(decision.title) }}</span>
              <span v-if="activeTab === 'my_projects'" class="row-waiting">
                {{
                  decision.waiting_on.length > 0
                    ? `waiting on ${decision.waiting_on.map((w) => w.display_name ?? w.id).join(', ')}`
                    : `no one holds ${decision.routed_role}`
                }}
              </span>
            </button>
          </li>
        </ul>

        <section class="proposals-section" data-testid="inbox-proposals-section">
          <header class="proposals-header">
            <h2>Proposals</h2>
            <p>ideas to improve the factory · nothing changes until you apply</p>
          </header>

          <p v-if="proposals.length === 0" class="empty-state">No proposals yet.</p>

          <ul v-else class="item-list" data-testid="inbox-proposal-list">
            <li v-for="proposal in proposals" :key="proposal.id">
              <button
                type="button"
                class="list-row"
                :class="{ selected: selectedKind === 'proposal' && selectedId === proposal.id }"
                :data-testid="`inbox-proposal-row-${proposal.id}`"
                @click="selectProposal(proposal.id)"
              >
                <span class="row-top">
                  <span class="row-kind">{{ proposal.definition_change }}</span>
                  <span class="row-project">{{ proposalStateLabel(proposal) }}</span>
                </span>
                <span class="row-title">{{ proposalTitle(proposal) }}</span>
              </button>
            </li>
          </ul>
        </section>
      </div>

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
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-5);
  color: var(--ink-primary);
}

.inbox-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.heading {
  margin: 0;
  font-size: var(--text-xl);
}

.subtitle {
  margin: var(--space-1) 0 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.tabs {
  display: inline-flex;
  gap: var(--space-1);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  padding: 2px;
  background: var(--ground-raised);
}

.tab-btn {
  padding: var(--space-1) var(--space-3);
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-sm);
}

.tab-btn.active {
  background: var(--ground-canvas);
  color: var(--ink-primary);
}

.inbox-panes {
  display: grid;
  grid-template-columns: minmax(280px, 380px) 1fr;
  gap: var(--space-4);
  align-items: start;
}

.list-pane {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.item-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.list-row {
  width: 100%;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-3);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
}

.list-row.selected {
  border-color: var(--accent-primary);
}

.row-top {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.row-kind {
  font-family: var(--font-mono);
  color: var(--accent-primary);
}

.row-project,
.row-waiting {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.row-title {
  font-size: var(--text-sm);
  font-weight: 500;
}

.proposals-section {
  border-top: 1px solid var(--line-subtle);
  padding-top: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.proposals-header h2 {
  margin: 0;
  font-size: var(--text-base);
}

.proposals-header p {
  margin: var(--space-1) 0 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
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
  font-size: var(--text-base);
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
  border-bottom: 1px solid var(--line-subtle);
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
  border-color: var(--accent-primary);
  color: var(--accent-primary);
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
