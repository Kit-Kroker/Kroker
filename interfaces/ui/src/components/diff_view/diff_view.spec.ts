import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DiffView from './DiffView.vue'

describe('DiffView', () => {
  it('renders header path and add/remove counts when path is provided', () => {
    // clause: DIFF_VIEW-1
    const w = mount(DiffView, {
      props: {
        path: 'brain/decisions.md',
        lines: [
          { kind: 'context', text: 'keep' },
          { kind: 'remove', text: 'old' },
          { kind: 'add', text: 'new 1' },
          { kind: 'add', text: 'new 2' },
        ],
      },
    })
    expect(w.find('.path').text()).toBe('brain/decisions.md')
    expect(w.find('.adds').text()).toBe('+2')
    expect(w.find('.removes').text()).toBe('−1')
  })

  it('renders line classes, prefixes, and plain text without HTML injection', () => {
    // clause: DIFF_VIEW-2
    const w = mount(DiffView, {
      props: {
        lines: [
          { kind: 'add', text: '<script>alert(1)</script>' },
          { kind: 'remove', text: 'removed line' },
        ],
      },
    })
    expect(w.find('.header').exists()).toBe(false)
    const rows = w.findAll('.cmp-diff-line')
    expect(rows).toHaveLength(2)
    expect(rows[0].classes()).toContain('cmp-diff-line-add')
    expect(rows[0].find('.prefix').text()).toBe('+')
    expect(rows[0].find('.text').text()).toBe('<script>alert(1)</script>')
    expect(rows[0].find('script').exists()).toBe(false)
    expect(rows[1].classes()).toContain('cmp-diff-line-remove')
    expect(rows[1].find('.prefix').text()).toBe('−')
  })

  it('renders line number gutters when line numbers are supplied', () => {
    // clause: DIFF_VIEW-3
    const w = mount(DiffView, {
      props: {
        lines: [
          { kind: 'remove', text: 'a', oldLine: 12 },
          { kind: 'add', text: 'b', newLine: 12 },
        ],
      },
    })
    const gutters = w.findAll('.gutter')
    expect(gutters.map((g) => g.text())).toEqual(['12', '', '', '12'])
  })

  it('renders emptyText when lines is empty', () => {
    // clause: DIFF_VIEW-4
    const w = mount(DiffView, {
      props: { path: 'empty.md', lines: [], emptyText: 'Nothing changed.' },
    })
    expect(w.find('.cmp-diff-empty').text()).toBe('Nothing changed.')
  })
})
