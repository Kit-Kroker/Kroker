import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PrincipalAvatar from './PrincipalAvatar.vue'

describe('PrincipalAvatar', () => {
  it('renders person initials and class', () => {
    // clause: PRINCIPAL_AVATAR-1
    const w = mount(PrincipalAvatar, { props: { kind: 'person', name: 'Ann Martin' } })
    expect(w.classes()).toContain('cmp-principal-avatar-person')
    expect(w.find('.mark').text()).toBe('AM')
    expect(w.find('.name').text()).toBe('Ann Martin')

    const single = mount(PrincipalAvatar, { props: { kind: 'person', name: 'Maxim' } })
    expect(single.find('.mark').text()).toBe('MA')
  })

  it('renders kroker as a solid square principal', () => {
    // clause: PRINCIPAL_AVATAR-2
    const w = mount(PrincipalAvatar, { props: { kind: 'kroker', name: 'Kroker' } })
    expect(w.classes()).toContain('cmp-principal-avatar-kroker')
    expect(w.find('.mark').text()).toBe('K')
  })

  it('renders agent session id, agent chip, and on behalf of', () => {
    // clause: PRINCIPAL_AVATAR-3
    const w = mount(PrincipalAvatar, {
      props: {
        kind: 'agent',
        name: 'builder-2',
        id: 'ses_bld_02',
        onBehalfOf: 'Billing',
      },
    })
    expect(w.classes()).toContain('cmp-principal-avatar-agent')
    expect(w.find('.name').classes()).toContain('is-mono')
    expect(w.find('.name').text()).toBe('ses_bld_02')
    expect(w.find('.chip').text()).toBe('agent')
    expect(w.find('.behalf').text()).toBe('on behalf of Billing')
  })

  it('degrades safely on an unknown principal kind', () => {
    // clause: PRINCIPAL_AVATAR-4
    const w = mount(PrincipalAvatar, {
      props: { kind: 'service_account', name: 'CI runner' },
    })
    expect(w.classes()).toContain('cmp-principal-avatar-unknown')
    expect(w.find('.chip').text()).toBe('service_account')
    expect(w.find('.name').text()).toBe('CI runner')
  })
})
