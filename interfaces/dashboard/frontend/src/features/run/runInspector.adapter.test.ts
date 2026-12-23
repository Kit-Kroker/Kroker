import { describe, expect, it } from 'vitest'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import { setClassBDecoder, resetClassBDecoder } from '../../shared/classB'
import { eventLine, pickSession } from './runInspector.adapter'

// T1803 RED: the inspector adapter's two pure functions. pickSession picks
// the first task whose claim stands (released_at null) and whose claimer is
// an agent session; eventLine turns a session event into { who, text }.

type Task = DataPlane['schemas']['Task']
type SessionEvent = DataPlane['schemas']['SessionEvent']

const task = (id: string, claimer: string | null, releasedAt: string | null = null): Task =>
  ({
    id,
    title: `Do ${id}`,
    status: claimer ? 'claimed' : 'open',
    claim: claimer
      ? {
          id: `clm_${id}`,
          claimer,
          fencing_value: 1,
          lease_expires_at: '2026-01-15T20:00:00Z',
          released_at: releasedAt,
        }
      : null,
    diverged: false,
  }) as Task

const event = (type: SessionEvent['type'], payload: Record<string, unknown>): SessionEvent =>
  ({ type, at: '2026-01-15T09:00:00Z', turn: 1, payload }) as SessionEvent

describe('runInspector.adapter', () => {
  it('pickSession takes the first unreleased ses_ claim', () => {
    expect(
      pickSession([
        task('T-01', 'usr_dana_01'),
        task('T-04', 'ses_live_01'),
        task('T-07', 'ses_other_02'),
      ]),
    ).toEqual({ sessionId: 'ses_live_01', taskId: 'T-04' })
  })

  it('a released claim and a person claim are skipped', () => {
    expect(
      pickSession([task('T-04', 'ses_gone', '2026-01-15T10:00:00Z'), task('T-05', 'usr_pat')]),
    ).toBeNull()
  })

  it('no tasks, or none claimed by a session, gives null', () => {
    expect(pickSession([])).toBeNull()
    expect(pickSession([task('T-04', 'usr_dana_01')])).toBeNull()
    expect(pickSession([task('T-04', null)])).toBeNull()
  })

  it('eventLine maps the four who classes and joins the readable strings', () => {
    // decodeClassB is identity in self-hosted: the wire text shows as written
    expect(eventLine(event('tool_call', { tool: 'deploy.keys.read', target: 'vault' }))).toEqual({
      who: 'tool',
      text: 'deploy.keys.read · vault',
    })
    expect(eventLine(event('file_write', { path: 'src/export.ts' }))).toEqual({
      who: 'tool',
      text: 'src/export.ts',
    })
    expect(eventLine(event('file_read', { path: 'a.ts' }))).toEqual({
      who: 'tool',
      text: 'a.ts',
    })
    expect(eventLine(event('command', { command: 'npm test' }))).toEqual({
      who: 'tool',
      text: 'npm test',
    })
    expect(eventLine(event('tool_result', { text: 'ok' }))).toEqual({
      who: 'tool',
      text: 'ok',
    })
    expect(eventLine(event('model_turn', { text: 'hello' }))).toEqual({
      who: 'agent',
      text: 'hello',
    })
    expect(eventLine(event('result', { text: 'done' }))).toEqual({ who: 'agent', text: 'done' })
    expect(eventLine(event('tool_denied', { rule: 'work.deploy' }))).toEqual({
      who: 'hook',
      text: 'work.deploy',
    })
    expect(eventLine(event('tool_deferred', { rule: 'work.steer' }))).toEqual({
      who: 'hook',
      text: 'work.steer',
    })
    expect(eventLine(event('compaction', {}))).toEqual({ who: 'system', text: 'compaction' })
  })

  it('the event text goes through the class-B decode entry point', () => {
    setClassBDecoder(() => 'DECODED')
    expect(eventLine(event('model_turn', { text: 'encoded' }))).toEqual({
      who: 'agent',
      text: 'DECODED',
    })
    resetClassBDecoder()
  })

  it('an unknown kind gives null and a readable payload-less event reads its type', () => {
    expect(eventLine(event('weird_kind', { text: 'nope' }))).toBeNull()
    expect(eventLine(event('tool_result', { exit: 3 }))).toEqual({
      who: 'tool',
      text: 'tool_result',
    })
  })
})
