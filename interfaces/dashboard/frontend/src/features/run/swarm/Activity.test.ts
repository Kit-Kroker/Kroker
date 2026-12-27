import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../../api/generated/data-plane/schema'
import Activity from './Activity.vue'

// T2002 RED: the activity list (v14 §5.5; FR-SWM-035; FR-X-018;
// P:1442-1450). One row per event in server order — the principal avatar,
// the glyph with its tone, the text and the local clock.

type ActivityRow = components['schemas']['ActivityRow']

const row = (over: Partial<ActivityRow>): ActivityRow =>
  ({
    time: '2026-12-01T10:00:00Z',
    principal: 'kroker',
    glyph: '■',
    text: 'T-02 moved to Verified',
    ...over,
  }) as ActivityRow

describe('Activity', () => {
  it('the heading and the summary line', () => {
    const w = mount(Activity, { props: { rows: [row({})], error: null } })
    const list = w.get('[data-testid="swarm-activity"]')
    expect(list.text()).toContain('Activity')
    expect(list.text()).toContain('claims · evidence · Brain edits · decisions')
  })

  it('one row per event in server order with avatar, glyph, text and clock', () => {
    const w = mount(Activity, {
      props: {
        rows: [
          row({}),
          row({
            principal: 'usr_tess',
            glyph: '✕',
            text: 'The **export** failed on row 9',
            time: '2026-12-01T10:05:00Z',
          }),
          row({ principal: 'ses_01', glyph: '✎', text: 'claimed T-02' }),
        ],
        error: null,
      },
    })
    const rows = w.findAll('[data-testid="swarm-activity-row"]')
    expect(rows).toHaveLength(3)
    // the principal reads as sent, the avatar maps the kind
    expect(rows[0].text()).toContain('kroker')
    expect(rows[1].text()).toContain('usr_tess')
    const glyphs = w.findAll('[data-testid="activity-glyph"]')
    expect(glyphs[0].text()).toBe('■')
    expect(glyphs[0].attributes('data-tone')).toBe('done')
    expect(glyphs[1].text()).toBe('✕')
    expect(glyphs[1].attributes('data-tone')).toBe('failed')
    expect(glyphs[2].text()).toBe('✎')
    expect(glyphs[2].attributes('data-tone')).toBe('running')
    // the text decodes
    expect(rows[1].text()).toContain('The **export** failed on row 9')
    // the clock reads local HH:MM built from the same instant
    const at = new Date('2026-12-01T10:05:00Z')
    const expected = `${String(at.getHours()).padStart(2, '0')}:${String(at.getMinutes()).padStart(2, '0')}`
    expect(rows[1].text()).toContain(expected)
  })

  it('empty reads its line; an error shows instead', () => {
    const w = mount(Activity, { props: { rows: [], error: null } })
    expect(w.text()).toContain('No activity recorded yet.')
    w.unmount()

    const failed = mount(Activity, {
      props: { rows: [], error: 'The activity could not be loaded.' },
    })
    expect(failed.text()).toContain('The activity could not be loaded.')
    failed.unmount()
  })
})
