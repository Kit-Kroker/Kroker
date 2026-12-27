import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ToggleSwitch from './ToggleSwitch.vue'

describe('ToggleSwitch', () => {
  it('renders a switch button labelled by its label', () => {
    // clause: TOGGLE_SWITCH-1
    const w = mount(ToggleSwitch, { props: { label: 'Pin the thread', modelValue: true } })
    const sw = w.find('button')
    expect(sw.attributes('role')).toBe('switch')
    expect(sw.attributes('aria-checked')).toBe('true')
    expect(sw.attributes('aria-label')).toBe('Pin the thread')
  })

  it('clicking an enabled switch emits the negated value', async () => {
    // clause: TOGGLE_SWITCH-2
    const on = mount(ToggleSwitch, { props: { label: 'L', modelValue: true } })
    await on.find('button').trigger('click')
    expect(on.emitted('update:modelValue')).toEqual([[false]])
    const off = mount(ToggleSwitch, { props: { label: 'L', modelValue: false } })
    await off.find('button').trigger('click')
    expect(off.emitted('update:modelValue')).toEqual([[true]])
  })

  it('a disabled switch emits nothing and stays put', async () => {
    // clause: TOGGLE_SWITCH-2
    const w = mount(ToggleSwitch, {
      props: { label: 'L', modelValue: false, disabled: true },
    })
    expect(w.find('button').attributes('disabled')).toBeDefined()
    await w.find('button').trigger('click')
    expect(w.emitted('update:modelValue')).toBeUndefined()
    expect(w.find('button').attributes('aria-checked')).toBe('false')
  })

  it('renders a track and a state-positioned knob', () => {
    // clause: TOGGLE_SWITCH-3
    const w = mount(ToggleSwitch, { props: { label: 'L', modelValue: true } })
    expect(w.find('.track').exists()).toBe(true)
    expect(w.find('.knob').exists()).toBe(true)
    expect(w.find('.track').classes()).toContain('is-on')
    const off = mount(ToggleSwitch, { props: { label: 'L', modelValue: false } })
    expect(off.find('.track').classes()).not.toContain('is-on')
  })
})
