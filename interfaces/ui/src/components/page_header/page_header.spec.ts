import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import PageHeader from './PageHeader.vue'

describe('PageHeader', () => {
  it('renders the title as an h1', () => {
    // clause: PAGE_HEADER-1
    const w = mount(PageHeader, { props: { title: 'Inbox' } })
    expect(w.find('h1').text()).toBe('Inbox')
    expect(w.find('h1').classes()).toContain('title')
  })

  it('renders the subtitle when given', () => {
    // clause: PAGE_HEADER-2
    expect(
      mount(PageHeader, { props: { title: 'Inbox' } })
        .find('.subtitle')
        .exists(),
    ).toBe(false)
    const w = mount(PageHeader, { props: { title: 'Inbox', subtitle: 'Decisions for you.' } })
    expect(w.find('.subtitle').text()).toBe('Decisions for you.')
  })

  it('renders the actions slot in the title row', () => {
    // clause: PAGE_HEADER-3
    const bare = mount(PageHeader, { props: { title: 'Inbox' } })
    expect(bare.find('.actions').exists()).toBe(false)
    const w = mount(PageHeader, {
      props: { title: 'Inbox' },
      slots: { actions: 'header actions' },
    })
    expect(w.find('.actions').text()).toBe('header actions')
  })
})

// T2202 K2: the screens keep their testids when their titles move into the
// primitive — titleTestid lands on the h1, absent when not given.
describe('PageHeader titleTestid (T2202)', () => {
  it('titleTestid renders on the h1', () => {
    // clause: PAGE_HEADER-4
    const w = mount(PageHeader, {
      props: { title: 'Inbox', titleTestid: 'inbox-title' },
    })
    expect(w.find('h1').attributes('data-testid')).toBe('inbox-title')
  })

  it('without titleTestid the h1 carries no testid', () => {
    // clause: PAGE_HEADER-4
    const w = mount(PageHeader, { props: { title: 'Inbox' } })
    expect(w.find('h1').attributes('data-testid')).toBeUndefined()
  })
})

describe('PageHeader subtitle slot and testid (T2202)', () => {
  it('the slot renders inside the subtitle line with its testid', () => {
    // clause: PAGE_HEADER-5
    const w = mount(PageHeader, {
      props: { title: 'Metrics', subtitleTestid: 'metrics-lede' },
      slots: { subtitle: 'Arms are in <a href="#/compare">Compare</a>.' },
    })
    const line = w.get('p.subtitle')
    expect(line.attributes('data-testid')).toBe('metrics-lede')
    expect(line.find('a').text()).toBe('Compare')
  })

  it('subtitleTestid lands on a string subtitle too', () => {
    // clause: PAGE_HEADER-5
    const w = mount(PageHeader, {
      props: { title: 'Work', subtitle: 'Every item.', subtitleTestid: 'work-subtitle' },
    })
    expect(w.get('p.subtitle').attributes('data-testid')).toBe('work-subtitle')
  })

  it('no subtitle and no slot renders no line', () => {
    // clause: PAGE_HEADER-5
    const w = mount(PageHeader, { props: { title: 'Work', subtitleTestid: 'work-subtitle' } })
    expect(w.find('p').exists()).toBe(false)
  })
})
