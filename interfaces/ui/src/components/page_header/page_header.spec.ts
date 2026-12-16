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
