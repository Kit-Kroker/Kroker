import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/control-plane/schema'
import Roster from './Roster.vue'

// T2001 RED: the roster (v14 §5.5; FR-SWM-032; FR-X-018; P:1399-1408). One
// slot per agent session — avatar, id, the internal/external kind, role and
// model line, the on-behalf line, the claim and the spend.

type Slot = components['schemas']['SwarmRun']['roster'][number]

const slot = (over: Partial<Slot> & { session_id: string }): Slot =>
  ({
    agent: 'agt_builder_01',
    kind: 'internal',
    harness: 'opencode',
    role: 'builder',
    locked: true,
    family: 'anthropic',
    model: 'claude-sonnet',
    active: true,
    claim: 'the load test',
    spend_usd: 1.25,
    ...over,
  }) as Slot

const mountRoster = (roster: Slot[]) => mount(Roster, { props: { roster } })

describe('Roster', () => {
  it('the heading and one slot per session with avatar, id and the agent chip', () => {
    const w = mountRoster([slot({ session_id: 'sess_01' }), slot({ session_id: 'sess_02' })])
    expect(w.get('[data-testid="swarm-roster"]').exists()).toBe(true)
    expect(w.text()).toContain('Agents')
    const slots = w.findAll('[data-testid^="roster-slot-"]')
    expect(slots.map((s) => s.attributes('data-testid'))).toEqual([
      'roster-slot-sess_01',
      'roster-slot-sess_02',
    ])
    expect(slots[0].text()).toContain('agt_builder_01')
    expect(slots[0].text()).toContain('agent')
    expect(slots[0].classes()).not.toContain('is-revoked')
  })

  it('internal reads Internal; external reads its harness', () => {
    const w = mountRoster([
      slot({ session_id: 'sess_01', kind: 'internal' }),
      slot({ session_id: 'sess_02', kind: 'external', harness: 'claude-code' }),
    ])
    const slots = w.findAll('[data-testid^="roster-slot-"]')
    expect(slots[0].get('[data-testid="roster-kind"]').text()).toBe('Internal')
    expect(slots[1].get('[data-testid="roster-kind"]').text()).toBe('External · claude-code')
  })

  it('the role line carries locked only when the slot is locked', () => {
    const w = mountRoster([
      slot({ session_id: 'sess_01', locked: true }),
      slot({ session_id: 'sess_02', locked: false }),
    ])
    const slots = w.findAll('[data-testid^="roster-slot-"]')
    expect(slots[0].get('[data-testid="roster-role"]').text()).toBe(
      'role builder · locked · anthropic · claude-sonnet',
    )
    expect(slots[1].get('[data-testid="roster-role"]').text()).toBe(
      'role builder · anthropic · claude-sonnet',
    )
  })

  it('the on-behalf line names the principal or says not recorded, then harness and state', () => {
    const w = mountRoster([
      slot({
        session_id: 'sess_01',
        on_behalf_of: { id: 'usr_ops', kind: 'person', display_name: 'Olga' },
      }),
      slot({ session_id: 'sess_02', on_behalf_of: { id: 'usr_ghost', kind: 'person' } }),
      slot({ session_id: 'sess_03', active: false }),
    ])
    const slots = w.findAll('[data-testid^="roster-slot-"]')
    expect(slots[0].get('[data-testid="roster-behalf"]').text()).toBe(
      'on behalf of Olga · opencode · active',
    )
    expect(slots[1].get('[data-testid="roster-behalf"]').text()).toBe(
      'on behalf of usr_ghost · opencode · active',
    )
    expect(slots[2].get('[data-testid="roster-behalf"]').text()).toBe(
      'on behalf of: not recorded · opencode · revoked',
    )
    expect(slots[2].classes()).toContain('is-revoked')
  })

  it('the claim and the spend', () => {
    const w = mountRoster([
      slot({ session_id: 'sess_01', claim: 'the load test', spend_usd: 1.25 }),
      slot({ session_id: 'sess_02', claim: null, spend_usd: null }),
    ])
    const slots = w.findAll('[data-testid^="roster-slot-"]')
    expect(slots[0].get('[data-testid="roster-claim"]').text()).toBe('claim: the load test')
    expect(slots[0].get('[data-testid="roster-spend"]').text()).toBe('$1.25')
    expect(slots[1].get('[data-testid="roster-claim"]').text()).toBe('claim: none')
    expect(slots[1].get('[data-testid="roster-spend"]').text()).toBe('unpriced')
  })

  it('an empty roster says no agents joined', () => {
    const w = mountRoster([])
    expect(w.text()).toContain('No agents have joined.')
  })
})
