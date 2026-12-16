import { defineProfiles } from '../../profile'
import ToggleSwitch from './ToggleSwitch.vue'

export default defineProfiles({
  component: 'toggle_switch',
  group: 'Forms',
  target: ToggleSwitch,
  profiles: [
    {
      name: 'on',
      summary: 'Switched on: the knob sits right on inverse ink.',
      props: { label: 'Pin the thread', modelValue: true },
    },
    {
      name: 'off',
      summary: 'Switched off: the knob sits left on a strong line.',
      props: { label: 'Pin the thread', modelValue: false },
    },
    {
      name: 'disabled',
      summary: 'Locked while a decision is in flight.',
      props: { label: 'Pin the thread', modelValue: true, disabled: true },
    },
  ],
})
