import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import P7RunLiveSession from './P7RunLiveSession.vue'

// T1803 RED: the live session block (v14 §5.1; FR-RUN-010/011/020).
// Props: sessionId, taskId, events, pulled (the task lock once pulled),
// canMutate, active, escalated (an open tool.escalation holds the session),
// steering, steerStatus, steerError. Emits steer, pull, push, release.

type SessionEvent = DataPlane['schemas']['SessionEvent']
type TaskLock = DataPlane['schemas']['TaskLock']

const ev = (type: SessionEvent['type'], payload: Record<string, unknown>): SessionEvent =>
  ({ type, at: '2026-01-15T09:00:00Z', turn: 1, payload }) as SessionEvent

const LOCK: TaskLock = {
  task_id: 'T-04',
  branch: 'sdlc/r-4182/T-04',
  // fencing is a string on the wire, and a pulled lock carries locked true
  fencing: '1',
  locked: true,
  // in the future, so the expiry hours are meaningful: now + 8h
  expires_at: new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString(),
} as TaskLock

const mountSession = (props: Record<string, unknown> = {}) =>
  mount(P7RunLiveSession, {
    props: {
      sessionId: 'ses_live_01',
      taskId: 'T-04',
      events: [] as SessionEvent[],
      pulled: null,
      canMutate: true,
      active: true,
      escalated: false,
      steering: false,
      steerStatus: null,
      steerError: null,
      ...props,
    },
  })

describe('P7RunLiveSession', () => {
  it('the head reads the session identity and the pull button', () => {
    const w = mountSession()
    expect(w.get('[data-testid="run-session-ref"]').text()).toBe('ses_live_01 · T-04')
    expect(w.get('[data-testid="run-pull-btn"]').text()).toBe('Pull to local')
    w.unmount()
  })

  it('without a session there is no pull button and the block says so', () => {
    const w = mountSession({ sessionId: null, taskId: null })
    expect(w.text()).toContain('No live session')
    expect(w.find('[data-testid="run-pull-btn"]').exists()).toBe(false)
    w.unmount()
  })

  it('an open tool.escalation blocks the pull with its sentence', () => {
    const w = mountSession({ escalated: true })
    const pull = w.get('[data-testid="run-pull-btn"]')
    expect((pull.element as HTMLButtonElement).disabled).toBe(true)
    expect(w.get('[data-testid="run-pull-blocked"]').text()).toBe(
      'Answer the tool escalation first.',
    )
    w.unmount()
  })

  it('once locked the block reads the branch sentence with the lock expiry', () => {
    const w = mountSession({ pulled: LOCK })
    const pulled = w.get('[data-testid="run-pulled"]')
    expect(pulled.text()).toContain('T-04 is on your machine')
    expect(pulled.text()).toContain('sdlc/r-4182/T-04')
    expect(pulled.text()).toContain('the run waits for you')
    // the lock was set for 8h: the hours read 8 (7 while the hour turns)
    expect(pulled.text()).toMatch(/lock expires in [78]h/)
    expect(w.get('[data-testid="run-push-btn"]').text()).toBe('⇡ Push back')
    expect(w.get('[data-testid="run-release-btn"]').text()).toBe('Release')
    w.unmount()
  })

  it('a lock without an expiry omits the sentence part', () => {
    const w = mountSession({ pulled: { ...LOCK, expires_at: null } as TaskLock })
    expect(w.get('[data-testid="run-pulled"]').text()).not.toContain('lock expires')
    w.unmount()
  })

  it('events render who and text; an unknown kind is not rendered', () => {
    const w = mountSession({
      events: [
        ev('tool_call', { tool: 'deploy.keys.read', target: 'vault' }),
        ev('model_turn', { text: 'hello' }),
        ev('tool_denied', { rule: 'work.deploy' }),
        ev('file_write', { path: 'src/export.ts' }),
        ev('compaction', {}),
        ev('weird_kind', { text: 'nope' }),
      ] as SessionEvent[],
    })
    const rows = w.findAll('[data-testid="session-event"]')
    // six wire events, five rendered: the unknown kind is dropped
    expect(rows.length).toBe(5)
    expect(w.findAll('[data-testid="session-event-who"]').length).toBeGreaterThan(0)
    expect(rows[0].find('[data-testid="session-event-who"]').text()).toBe('tool')
    expect(rows[0].find('[data-testid="session-event-text"]').text()).toBe(
      'deploy.keys.read · vault',
    )
    expect(rows[1].find('[data-testid="session-event-who"]').text()).toBe('agent')
    expect(rows[2].find('[data-testid="session-event-who"]').text()).toBe('hook')
    expect(rows[2].find('[data-testid="session-event-text"]').text()).toBe('work.deploy')
    expect(rows[3].find('[data-testid="session-event-text"]').text()).toContain('src/export.ts')
    expect(rows[4].find('[data-testid="session-event-who"]').text()).toBe('system')
    w.unmount()
  })

  it('an event with no readable payload reads its type, never raw JSON', () => {
    const w = mountSession({ events: [ev('tool_result', { exit: 3 })] })
    expect(w.get('[data-testid="session-event-text"]').text()).toBe('tool_result')
    expect(w.get('[data-testid="session-event-text"]').text()).not.toContain('{')
    w.unmount()
  })

  it('steer shows for a mutating principal on an active run, without a session', () => {
    const w = mountSession({ sessionId: null, taskId: null })
    expect(w.get('[data-testid="run-steer-form"]').exists()).toBe(true)
    const input = w.get('[data-testid="run-steer-input"]')
    expect(input.attributes('placeholder')).toBe('Steer the agent…')
    expect(input.attributes('aria-label')).toBe('Guidance for the agent')
    expect(w.get('[data-testid="run-steer-submit"]').text()).toBe('Send')
    expect(w.get('[data-testid="run-steer-help"]').text()).toBe(
      'Delivered as a user turn at the next tool boundary.',
    )
    w.unmount()

    const viewer = mountSession({ canMutate: false })
    expect(viewer.find('[data-testid="run-steer-form"]').exists()).toBe(false)
    viewer.unmount()

    const done = mountSession({ active: false })
    expect(done.find('[data-testid="run-steer-form"]').exists()).toBe(false)
    done.unmount()
  })

  it('while an escalation is open the help reads the queued sentence', () => {
    const w = mountSession({ escalated: true })
    expect(w.get('[data-testid="run-steer-help"]').text()).toBe(
      'Guidance is queued and delivered when it resumes.',
    )
    w.unmount()
  })

  it('after a send the wire delivery decides the help', async () => {
    const w = mountSession({ steerStatus: 'Guidance is queued and delivered when it resumes.' })
    expect(w.get('[data-testid="run-steer-help"]').text()).toBe(
      'Guidance is queued and delivered when it resumes.',
    )
    w.unmount()
    const err = mountSession({ steerError: 'Could not steer run' })
    expect(err.get('[data-testid="run-steer-error"]').text()).toBe('Could not steer run')
    err.unmount()
  })
})
