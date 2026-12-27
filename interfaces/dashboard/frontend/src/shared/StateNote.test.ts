import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import StateNote from './StateNote.vue'

// T2202 K1: the shared state line (v14 §0; FR-X-018). One component for
// every screen-, tab- and panel-level loading, empty and error line: the
// kind drives the role and the data-state, the slot is the message, and
// data-testid and class fall through so existing hooks survive.

describe('StateNote', () => {
  it('a loading note carries role=status and its data-state', () => {
    const w = mount(StateNote, {
      props: { kind: 'loading' },
      slots: { default: 'Loading agent sessions…' },
    })
    const p = w.get('p.state-note')
    expect(p.attributes('data-state')).toBe('loading')
    expect(p.attributes('role')).toBe('status')
    expect(p.text()).toBe('Loading agent sessions…')
  })

  it('an error note carries role=alert', () => {
    const w = mount(StateNote, {
      props: { kind: 'error' },
      slots: { default: 'Could not load experiments' },
    })
    const p = w.get('p.state-note')
    expect(p.attributes('data-state')).toBe('error')
    expect(p.attributes('role')).toBe('alert')
    expect(p.text()).toBe('Could not load experiments')
  })

  it('an empty note carries no role', () => {
    const w = mount(StateNote, {
      props: { kind: 'empty' },
      slots: { default: 'No agent sessions connected yet.' },
    })
    const p = w.get('p.state-note')
    expect(p.attributes('data-state')).toBe('empty')
    expect(p.attributes('role')).toBeUndefined()
    expect(p.text()).toBe('No agent sessions connected yet.')
  })

  it('data-testid and class fall through to the root', () => {
    const w = mount(StateNote, {
      props: { kind: 'loading' },
      attrs: { 'data-testid': 'agents-loading', class: 'extra' },
      slots: { default: 'Loading agent sessions…' },
    })
    const p = w.get('p.state-note')
    expect(p.attributes('data-testid')).toBe('agents-loading')
    expect(p.classes()).toContain('state-note')
    expect(p.classes()).toContain('extra')
  })

  it('the root is a single p element with no wrapper', () => {
    const w = mount(StateNote, { props: { kind: 'empty' }, slots: { default: 'Nothing here.' } })
    expect(w.element.tagName).toBe('P')
    expect(w.element.innerHTML).toBe('Nothing here.')
  })
})
