import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/control-plane/schema'
import Steer from './Steer.vue'

// T2002 RED: the steer box (v14 §5.5; FR-SWM-034; P:1442-1450). Chips choose
// the whole swarm or one active agent; a send trims the text and names the
// agent only when chosen; status clears the input; resetKey resets both.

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
    claim: null,
    spend_usd: null,
    ...over,
  }) as Slot

const ROSTER = [
  slot({ session_id: 'sess_01', agent: 'agt_builder_01' }),
  slot({ session_id: 'sess_02', agent: 'agt_reviewer_01' }),
  slot({ session_id: 'sess_03', agent: 'agt_auditor_01', active: false }),
]

const mountSteer = (
  over: {
    sending?: boolean
    status?: string | null
    error?: string | null
    resetKey?: string
  } = {},
) =>
  mount(Steer, {
    props: {
      roster: ROSTER,
      sending: over.sending ?? false,
      status: over.status ?? null,
      error: over.error ?? null,
      resetKey: over.resetKey ?? 'swarm-1',
    },
  })

describe('Steer', () => {
  it('the heading and the target chips: whole swarm default, active agents only', async () => {
    const w = mountSteer()
    const box = w.get('[data-testid="swarm-steer"]')
    expect(box.text()).toContain('Steer')
    const target = box.get('[data-testid="swarm-steer-target"]')
    const chips = target.findAll('button')
    expect(chips.map((c) => c.attributes('data-testid'))).toEqual([
      'swarm-steer-to-all',
      'swarm-steer-to-sess_01',
      'swarm-steer-to-sess_02',
    ]) // the revoked agent has no chip
    expect(chips[0].text()).toBe('Whole swarm')
    expect(chips[0].attributes('aria-pressed')).toBe('true')
    expect(chips[1].text()).toBe('agt_builder_01')
    expect(chips[1].attributes('aria-pressed')).toBe('false')
    await chips[1].trigger('click')
    expect(chips[1].attributes('aria-pressed')).toBe('true')
    expect(chips[0].attributes('aria-pressed')).toBe('false')
  })

  it('the input, the submit labels and the disabled gate', async () => {
    const w = mountSteer()
    const input = w.get('[data-testid="swarm-steer-input"]')
    expect(input.attributes('placeholder')).toBe('Guidance for the swarm or one agent…')
    const submit = w.get('[data-testid="swarm-steer-submit"]')
    expect(submit.text()).toBe('Send')
    expect((submit.element as HTMLButtonElement).disabled).toBe(true) // blank

    await input.setValue('   ')
    expect((submit.element as HTMLButtonElement).disabled).toBe(true)
    await input.setValue('Focus on p95 latency')
    expect((submit.element as HTMLButtonElement).disabled).toBe(false)
  })

  it('a send trims the text, names the agent only when chosen, and clears the input on status', async () => {
    const w = mountSteer()
    await w.get('[data-testid="swarm-steer-to-sess_01"]').trigger('click')
    await w.get('[data-testid="swarm-steer-input"]').setValue('  Focus on p95  ')
    await w.get('form').trigger('submit')
    expect(w.emitted('send')).toEqual([[{ text: 'Focus on p95', agent: 'sess_01' }]])

    await w.get('[data-testid="swarm-steer-to-all"]').trigger('click')
    await w.get('[data-testid="swarm-steer-input"]').setValue('Wrap up')
    await w.get('form').trigger('submit')
    expect(w.emitted('send')[1]).toEqual([{ text: 'Wrap up' }])

    // status arrives: the box shows it and the input clears
    await w.setProps({ status: 'Delivered to swarm' })
    expect(w.get('[data-testid="swarm-steer-status"]').text()).toBe('Delivered to swarm')
    expect((w.get('[data-testid="swarm-steer-input"]').element as HTMLInputElement).value).toBe('')
    await flushPromises()
  })

  it('sending disables and relabels; error shows', () => {
    const busy = mountSteer({ sending: true, status: null })
    busy.get('[data-testid="swarm-steer-input"]').setValue('hello')
    const submit = busy.get('[data-testid="swarm-steer-submit"]')
    expect(submit.text()).toBe('Sending…')
    expect((submit.element as HTMLButtonElement).disabled).toBe(true)
    busy.unmount()

    const failed = mountSteer({ error: 'The swarm is not accepting guidance.' })
    expect(failed.get('[data-testid="swarm-steer"]').text()).toContain(
      'The swarm is not accepting guidance.',
    )
    failed.unmount()
  })

  it('a footnote carries the delivery rule; a resetKey change clears text and target', async () => {
    const w = mountSteer()
    expect(w.get('[data-testid="swarm-steer"]').text()).toContain(
      'Delivered at the agent’s next claim. Guidance never changes a verified status.',
    )
    await w.get('[data-testid="swarm-steer-input"]').setValue('hello')
    await w.get('[data-testid="swarm-steer-to-sess_02"]').trigger('click')
    await w.setProps({ resetKey: 'swarm-1-after-cancel' })
    await flushPromises()
    expect((w.get('[data-testid="swarm-steer-input"]').element as HTMLInputElement).value).toBe('')
    expect(w.get('[data-testid="swarm-steer-to-all"]').attributes('aria-pressed')).toBe('true')
  })
})
