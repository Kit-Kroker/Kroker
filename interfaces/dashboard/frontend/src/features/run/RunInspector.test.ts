import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import type { components } from '../../api/generated/control-plane/schema'
import P7DecisionCard from '../../shared/P7DecisionCard.vue'
import RunInspector from './RunInspector.vue'

// T1803 RED: the run inspector (v14 §5.1; FR-RUN-002; P:418-518). Props:
// node, decision (an open tool.escalation), tasks (board tasks), session,
// pulled, canMutate, active. Kind, type, title, purpose; the status box;
// the model rows and defect note; the code node's inner block, session and
// escalation card; activations, refs and ports.

type RunNode = components['schemas']['RunGraph']['nodes'][number]
type Decision = components['schemas']['Decision']
type Task = DataPlane['schemas']['Task']

const TOOL_ESCALATION: Decision = {
  id: 'dec_run_tool_01',
  version: 3,
  kind: 'tool.escalation',
  label: 'Tool escalation',
  run_id: 'run_c_01',
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  work_item: 'T-04',
  routed_role: 'tech_lead',
  waiting_on: [{ id: 'usr_dana_01', kind: 'person', display_name: 'Dana' }],
  title: 'Tool escalation on code',
  lead: 'The code agent asked for a tool the run does not carry.',
  facts: [
    { zone: 'system', text: 'Tool: deploy.keys.read' },
    { zone: 'agent', text: 'Attempt: publish the export bundle' },
  ],
  answers: [
    { id: 'approve', label: 'Approve', requires_text: false },
    { id: 'deny', label: 'Deny', requires_text: true },
  ],
  chat: null,
  also_sent_to: [],
  technical: {
    type: 'decision.opened',
    run: 'run_c_01',
    node: 'gate.tool_escalation',
    schema: 'EventHint',
    raw: {},
    policy_text: 'Tech lead decides this kind',
    state: 'open',
  },
  state: 'open',
  opened_at: '2026-12-01T09:07:00Z',
  no_answer_deadline: null,
  answered: null,
}

const mountInspector = (props: Record<string, unknown> = {}) =>
  mount(RunInspector, {
    props: {
      node: {
        id: 'code',
        type: 'code',
        kind: 'harness',
        status: 'active',
        purpose: 'Write the export endpoint',
        activations: { attempts: 2, durations_s: [30, 45] },
        model: { configured: 'glm', answered: 'glm', defect_note: null },
        artifacts: [],
        ports: [],
      },
      escalations: [] as Decision[],
      tasks: [],
      session: null,
      pulled: null,
      canMutate: true,
      canJudge: true,
      active: true,
      ...props,
    },
    attachTo: document.body,
  })

describe('RunInspector', () => {
  it('the header reads the kind, the type, the title and the decoded purpose', () => {
    const w = mountInspector()
    expect(w.get('[data-testid="inspector-kind"]').text()).toBe('harness')
    expect(w.get('[data-testid="inspector-type"]').text()).toBe('code')
    expect(w.get('[data-testid="inspector-title"]').text()).toBe('code')
    expect(w.get('[data-testid="inspector-purpose"]').text()).toBe('Write the export endpoint')
    w.unmount()
  })

  it('a node without a purpose shows no purpose line', () => {
    const w = mountInspector({
      node: { id: 'merge', type: 'merge', kind: 'kroker', status: 'pending' },
    })
    expect(w.find('[data-testid="inspector-purpose"]').exists()).toBe(false)
    w.unmount()
  })

  it.each([
    ['done', 'done'],
    ['active', 'running'],
    ['blocked', 'waiting'],
    ['failed', 'failed'],
    ['pending', 'not reached'],
    ['skipped', 'not reached'],
  ] as const)('the status box turns %s into "%s"', (wire, label) => {
    const w = mountInspector({ node: { id: 'n', type: 't', kind: 'k', status: wire } })
    const box = w.get('[data-testid="run-node-inspector"]')
    expect(w.get('[data-testid="inspector-status-label"]').text()).toBe(label)
    expect(w.get('[data-testid="inspector-status-raw"]').text()).toBe(wire)
    expect(box.attributes('data-status')).toBe(wire)
    w.unmount()
  })

  it('the model box holds the configured and answered rows', () => {
    const w = mountInspector()
    expect(w.get('[data-testid="inspector-model"]').text()).toContain('configured')
    expect(w.get('[data-testid="inspector-model"]').text()).toContain('answered')
    expect(w.get('[data-testid="inspector-model-configured"]').text()).toBe('glm')
    expect(w.get('[data-testid="inspector-model-answered"]').text()).toBe('glm')
    expect(w.find('[data-testid="inspector-defect-note"]').exists()).toBe(false)
    w.unmount()
  })

  it('a differing model or a wire note shows the defect note', () => {
    const differed = mountInspector({
      node: {
        id: 'code',
        type: 'code',
        kind: 'harness',
        status: 'active',
        model: { configured: 'glm', answered: 'claude', defect_note: null },
      },
    })
    expect(differed.get('[data-testid="inspector-defect-note"]').text()).toBe(
      'Configured glm but claude answered.',
    )
    differed.unmount()
    const noted = mountInspector({
      node: {
        id: 'code',
        type: 'code',
        kind: 'harness',
        status: 'active',
        model: { configured: 'glm', answered: 'glm', defect_note: 'harness overrode the model.' },
      },
    })
    expect(noted.get('[data-testid="inspector-defect-note"]').text()).toBe(
      'harness overrode the model.',
    )
    noted.unmount()
  })

  it('only the code node carries the inner block with the task list', () => {
    const tasks: Task[] = [
      {
        id: 'T-04',
        title: 'Write the export endpoint',
        status: 'claimed',
        claim: {
          id: 'clm_1',
          claimer: 'ses_live_01',
          fencing_value: 1,
          lease_expires_at: '2026-01-15T20:00:00Z',
          released_at: null,
        },
        diverged: false,
      },
      {
        id: 'T-05',
        title: 'Wire the CSV writer',
        status: 'open',
        claim: null,
        diverged: false,
      },
    ] as Task[]
    const w = mountInspector({ tasks })
    expect(w.get('[data-testid="inspector-inner"]').text()).toContain('Inside code · read-only')
    expect(w.get('[data-testid="run-open-board-btn"]').text()).toBe('Board →')
    const rows = w.findAll('[data-testid="inspector-task"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('T-04')
    expect(rows[0].text()).toContain('Write the export endpoint')
    expect(rows[0].text()).toContain('claimed')
    expect(rows[0].text()).toContain('ses_live_01')
    expect(rows[1].text()).toContain('T-05')
    w.unmount()

    const empty = mountInspector({
      node: { id: 'review', type: 'review', kind: 'kroker', status: 'pending' },
    })
    expect(empty.find('[data-testid="inspector-inner"]').exists()).toBe(false)
    empty.unmount()

    const noTasks = mountInspector()
    expect(noTasks.get('[data-testid="inspector-inner"]').text()).toContain('No tasks yet')
    noTasks.unmount()
  })

  it('activations read the attempts and one row per duration; none at zero', () => {
    const w = mountInspector()
    expect(w.get('[data-testid="inspector-activations"]').text()).toContain('2')
    const rows = w.findAll('[data-testid="inspector-activation"]')
    expect(rows.map((r) => r.text())).toEqual(['#1 30s', '#2 45s'])
    w.unmount()

    const never = mountInspector({
      node: {
        id: 'merge',
        type: 'merge',
        kind: 'kroker',
        status: 'pending',
        activations: { attempts: 0, durations_s: [] },
      },
    })
    expect(never.find('[data-testid="inspector-activations"]').exists()).toBe(false)
    never.unmount()
  })

  it('refs and ports render as rows when the wire carries them, and are absent otherwise', () => {
    const full = mountInspector({
      node: {
        id: 'code',
        type: 'code',
        kind: 'harness',
        status: 'active',
        artifacts: ['claim:plan.json'],
        ports: ['done', 'blocked'],
      },
    })
    const refs = full.findAll('[data-testid="inspector-ref"]')
    expect(refs.map((r) => r.text())).toEqual(['claim:plan.json'])
    const ports = full.findAll('[data-testid="inspector-port"]')
    expect(ports.map((p) => p.text())).toEqual(['done', 'blocked'])
    full.unmount()

    const bare = mountInspector({
      node: { id: 'code', type: 'code', kind: 'harness', status: 'active' },
    })
    expect(bare.findAll('[data-testid="inspector-ref"]')).toHaveLength(0)
    expect(bare.findAll('[data-testid="inspector-port"]')).toHaveLength(0)
    bare.unmount()
  })

  it('an open tool.escalation on the code node shows the jump, the cards and the answer labels', async () => {
    const w = mountInspector({ escalations: [TOOL_ESCALATION] })
    expect(w.get('[data-testid="inspector-decision-jump"]').exists()).toBe(true)
    const escalation = w.get('[data-testid="inspector-escalation"]')
    expect(escalation.exists()).toBe(true)
    // the whole wire decision reaches the shared card
    const cards = escalation.findAllComponents(P7DecisionCard)
    expect(cards).toHaveLength(1)
    expect(escalation.text()).toContain('Tool escalation on code')
    // the wire's answer labels render on the card
    expect(escalation.text()).toContain('Approve')
    expect(escalation.text()).toContain('Deny')
    // answering re-emits the card's answer payload as it comes
    const payload = { decisionId: 'dec_run_tool_01', version: 3, outcome: 'approve' }
    cards[0].vm.$emit('answer', payload)
    await flushPromises()
    expect(w.emitted('answer')).toEqual([[payload]])
    w.unmount()
  })

  it('two escalations render two cards; canJudge rides along', () => {
    const second = {
      ...TOOL_ESCALATION,
      id: 'dec_run_tool_02',
      title: 'Tool escalation on review',
    } as Decision
    const w = mountInspector({ escalations: [TOOL_ESCALATION, second], canJudge: false })
    const cards = w.get('[data-testid="inspector-escalation"]').findAllComponents(P7DecisionCard)
    expect(cards).toHaveLength(2)
    // the pass-through reaches the shared card
    expect(cards.every((card) => card.props('canJudge') === false)).toBe(true)
    w.unmount()
  })

  it('the jump never asks a principal that cannot judge to approve (FR-X-009)', () => {
    const w = mountInspector({ escalations: [TOOL_ESCALATION], canJudge: false })
    const jump = w.get('[data-testid="inspector-decision-jump"]')
    expect(jump.text()).toContain('Tool escalation · waiting for a person')
    expect(jump.text()).not.toMatch(/approve|deny/i)
    w.unmount()
  })

  it('only the code node shows escalations', () => {
    const w = mountInspector({
      node: { id: 'review', type: 'review', kind: 'kroker', status: 'pending' },
      escalations: [TOOL_ESCALATION],
    })
    expect(w.find('[data-testid="inspector-escalation"]').exists()).toBe(false)
    expect(w.find('[data-testid="inspector-decision-jump"]').exists()).toBe(false)
    w.unmount()
    const plain = mountInspector()
    expect(plain.find('[data-testid="inspector-decision-jump"]').exists()).toBe(false)
    expect(plain.find('[data-testid="inspector-escalation"]').exists()).toBe(false)
    plain.unmount()
  })

  it('the session block hangs under the inspector and takes its props', async () => {
    // RunInspector passes sessionId/taskId, events and the steer state down
    // to P7RunLiveSession; one rendered event proves the pass-through
    const w = mountInspector({
      session: { sessionId: 'ses_live_01', taskId: 'T-04' },
      events: [
        {
          type: 'tool_call',
          at: '2026-12-01T09:01:00Z',
          turn: 1,
          payload: { tool: 'deploy.keys.read' },
        },
      ],
      steerStatus: 'Guidance is queued and delivered when it resumes.',
    })
    await flushPromises()
    expect(w.get('[data-testid="run-live-session"]').exists()).toBe(true)
    expect(w.get('[data-testid="run-session-ref"]').text()).toBe('ses_live_01 · T-04')
    await flushPromises()
    expect(w.findAll('[data-testid="session-event"]').length).toBeGreaterThan(0)
    w.unmount()
    const idle = mountInspector()
    expect(idle.get('[data-testid="run-live-session"]').text()).toContain('No live session')
    idle.unmount()
  })
})
