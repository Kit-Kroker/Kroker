import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/control-plane/schema'
import Criteria from './Criteria.vue'

// T2001 RED: the acceptance criteria (v14 §5.5; FR-SWM-031; FR-X-011;
// P:1387-1398). One row per criterion — the text in words, the agent zone
// dashed, the system zone solid — with the footnote.

type Criterion = components['schemas']['SwarmRun']['criteria'][number]

const criterion = (over: Partial<Criterion>): Criterion =>
  ({
    text: 'Every public endpoint answers within 200 ms',
    agent_says: 'done',
    verification: 'not_verified',
    ...over,
  }) as Criterion

const mountCriteria = (criteria: Criterion[]) => mount(Criteria, { props: { criteria } })

describe('Criteria', () => {
  it('the heading, numbered rows and the decoded text', () => {
    const w = mountCriteria([
      criterion({}),
      criterion({ text: 'Load test holds 500 req/s', verification: 'verified_by_kroker' }),
    ])
    expect(w.get('[data-testid="swarm-criteria"]').exists()).toBe(true)
    expect(w.text()).toContain('Acceptance criteria')
    const rows = w.findAll('[data-testid^="swarm-criterion-"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('1.')
    expect(rows[1].text()).toContain('2.')
    expect(rows[0].text()).toContain('Every public endpoint answers within 200 ms')
  })

  it('the agent zone reads what the agent said, marked said', () => {
    const w = mountCriteria([
      criterion({ agent_says: 'done' }),
      criterion({ agent_says: 'working' }),
      criterion({ agent_says: null }),
    ])
    const zones = w.findAll('[data-testid="criterion-agent-zone"]')
    expect(zones[0].text()).toBe('Agent says: done')
    expect(zones[0].attributes('data-said')).toBe('true')
    expect(zones[1].text()).toBe('Agent says: working')
    expect(zones[1].attributes('data-said')).toBe('false')
    expect(zones[2].text()).toBe('Agent says: nothing yet')
    expect(zones[2].attributes('data-said')).toBe('false')
  })

  it('the system zone reads the verification with its tone', () => {
    const w = mountCriteria([
      criterion({
        verification: 'verified_by_person',
        verified_by: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      }),
      criterion({ verification: 'check_failed' }),
      criterion({ verification: 'undecided' }),
      criterion({ verification: 'verified_by_kroker' }),
      criterion({ verification: 'not_verified' }),
    ])
    const zones = w.findAll('[data-testid="criterion-system-zone"]')
    expect(zones[0].text()).toBe('Verified by Tess (person)')
    expect(zones[0].attributes('data-tone')).toBe('done')
    expect(zones[1].text()).toBe('Kroker: check failed')
    expect(zones[1].attributes('data-tone')).toBe('failed')
    expect(zones[2].text()).toBe('Checks could not decide · a person decides')
    expect(zones[2].attributes('data-tone')).toBe('waiting')
    expect(zones[3].text()).toBe('Verified by Kroker')
    expect(zones[4].text()).toBe('Not verified yet')
  })

  it('the footnote and the empty line', () => {
    const w = mountCriteria([criterion({})])
    expect(w.get('[data-testid="criteria-footnote"]').text()).toBe(
      'Dashed: what an agent says (agent zone). Solid: what Kroker or a person verified (system zone). Only the solid one counts.',
    )
    w.unmount()
    const empty = mountCriteria([])
    expect(empty.text()).toContain('No criteria recorded.')
    empty.unmount()
  })
})
