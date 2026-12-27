import { describe, it, expect } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import CommandPalette from './CommandPalette.vue'

// 018 T016 (RED): the ⌘K palette. Stable hooks the implementation (T017)
// must carry: data-testid palette-backdrop / palette-input / palette-command,
// and aria-selected="true" on the highlighted command.

const COMMANDS = [
  { id: 'review-r1', label: 'Review r1 pending gate', hint: 'waiting' },
  { id: 'open-inbox', label: 'Open Inbox', hint: '2 pending' },
  { id: 'open-fleet', label: 'Open Fleet', hint: '' },
]

const mountPalette = (props: Record<string, unknown> = {}, attachToBody = false) =>
  mount(CommandPalette, {
    props: { open: true, commands: COMMANDS, ...props },
    attachTo: attachToBody ? document.body : undefined,
  })

const commandEls = (w: ReturnType<typeof mountPalette>) =>
  w.findAll('[data-testid="palette-command"]')

const selected = (w: ReturnType<typeof mountPalette>) =>
  commandEls(w).map((el) => el.attributes('aria-selected') === 'true')

describe('CommandPalette', () => {
  it('renders nothing at all when open is false', () => {
    // clause: COMMAND_PALETTE-1
    const w = mountPalette({ open: false })
    expect(w.find('[data-testid="palette-backdrop"]').exists()).toBe(false)
    expect(commandEls(w)).toHaveLength(0)
    expect(w.text()).toBe('')
  })

  it('renders each command with its label and hint', () => {
    // clause: COMMAND_PALETTE-2
    const w = mountPalette()
    const items = commandEls(w)
    expect(items).toHaveLength(3)
    expect(items[1].text()).toContain('Open Inbox')
    expect(items[1].text()).toContain('2 pending')
  })

  it('filters commands by label, case-insensitively', async () => {
    // clause: COMMAND_PALETTE-3
    const w = mountPalette()
    await w.find('[data-testid="palette-input"]').setValue('INBOX')
    const items = commandEls(w)
    expect(items).toHaveLength(1)
    expect(items[0].text()).toContain('Open Inbox')
  })

  it('ArrowDown and ArrowUp move the highlight; Enter runs the highlighted command', async () => {
    // clause: COMMAND_PALETTE-4
    const w = mountPalette()
    const input = w.find('[data-testid="palette-input"]')
    expect(selected(w)).toEqual([true, false, false])

    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(selected(w)).toEqual([false, true, false])
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(selected(w)).toEqual([false, false, true])
    await input.trigger('keydown', { key: 'ArrowUp' })
    expect(selected(w)).toEqual([false, true, false])

    await input.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('run')).toEqual([['open-inbox']])
  })

  it('Escape and a backdrop click each emit close', async () => {
    // clause: COMMAND_PALETTE-5
    const w = mountPalette()
    await w.find('[data-testid="palette-input"]').trigger('keydown', { key: 'Escape' })
    expect(w.emitted('close')).toHaveLength(1)
    await w.find('[data-testid="palette-backdrop"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(2)
  })
})

describe('CommandPalette (T1404 fidelity, RED)', () => {
  it('renders the shortcut hint beside the input when the prop is set', () => {
    // clause: COMMAND_PALETTE-9
    const w = mountPalette({ shortcutHint: 'Ctrl+K' })
    const hint = w.find('.shortcut-hint')
    expect(hint.exists()).toBe(true)
    expect(hint.text()).toBe('Ctrl+K')
    w.unmount()
  })

  it('renders no shortcut hint element without the prop', () => {
    // clause: COMMAND_PALETTE-9
    const w = mountPalette()
    expect(w.find('.shortcut-hint').exists()).toBe(false)
    w.unmount()
  })

  it('opening moves focus into the input; closing gives it back', async () => {
    // clause: COMMAND_PALETTE-10
    document.body.innerHTML = '<button data-testid="elsewhere">elsewhere</button>'
    const elsewhere = document.querySelector('[data-testid="elsewhere"]') as HTMLElement
    elsewhere.focus()
    const w = mountPalette({ open: false }, true)
    await w.setProps({ open: true })
    const input = w.find('[data-testid="palette-input"]')
    expect(document.activeElement, 'the input takes focus on open').toBe(input.element)
    await w.setProps({ open: false })
    await flushPromises()
    expect(document.activeElement, 'focus returns to the element focused before').toBe(elsewhere)
    w.unmount()
    elsewhere.remove()
  })

  it('a palette mounted already open steals no focus', () => {
    // clause: COMMAND_PALETTE-10
    document.body.innerHTML = '<button data-testid="elsewhere">elsewhere</button>'
    const elsewhere = document.querySelector('[data-testid="elsewhere"]') as HTMLElement
    elsewhere.focus()
    const w = mountPalette({}, true)
    expect(document.activeElement).not.toBe(w.find('[data-testid="palette-input"]').element)
    w.unmount()
    elsewhere.remove()
  })

  it('pointing a row with the mouse moves the highlight', async () => {
    // clause: COMMAND_PALETTE-8
    const w = mountPalette()
    await commandEls(w)[1].trigger('mouseenter')
    expect(selected(w)).toEqual([false, true, false])
    await commandEls(w)[0].trigger('mouseenter')
    expect(selected(w)).toEqual([true, false, false])
    w.unmount()
  })

  it('arrowing keeps the highlighted row scrolled into view', async () => {
    // clause: COMMAND_PALETTE-11
    const scrolled: Element[] = []
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolled.push(this)
    }
    try {
      const w = mountPalette()
      const input = w.find('[data-testid="palette-input"]')
      await input.trigger('keydown', { key: 'ArrowDown' })
      await input.trigger('keydown', { key: 'ArrowDown' })
      expect(scrolled).toContain(commandEls(w)[2].element)
      w.unmount()
    } finally {
      Element.prototype.scrollIntoView = original
    }
  })
})

describe('CommandPalette (chaos, 018 T016 RED)', () => {
  it('a filter that matches nothing renders no command and Enter runs nothing', async () => {
    // clause: COMMAND_PALETTE-3
    const w = mountPalette()
    const input = w.find('[data-testid="palette-input"]')
    await input.setValue('zzz-no-such-command')
    expect(commandEls(w)).toHaveLength(0)
    await input.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('run') ?? []).toEqual([])
  })

  it('ArrowUp at the first command and ArrowDown at the last both clamp, no wrap', async () => {
    // clause: COMMAND_PALETTE-4
    const w = mountPalette()
    const input = w.find('[data-testid="palette-input"]')
    await input.trigger('keydown', { key: 'ArrowUp' })
    expect(selected(w)).toEqual([true, false, false])

    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'ArrowDown' })
    expect(selected(w)).toEqual([false, false, true])
    await input.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('run')).toEqual([['open-fleet']])
  })

  it('typing a new filter resets the highlight to the first visible command', async () => {
    // clause: COMMAND_PALETTE-4
    const w = mountPalette()
    const input = w.find('[data-testid="palette-input"]')
    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.setValue('open')
    // 'open' matches Open Inbox and Open Fleet; the highlight restarts at the first match.
    expect(selected(w)).toEqual([true, false])
    await input.trigger('keydown', { key: 'Enter' })
    expect(w.emitted('run')).toEqual([['open-inbox']])
  })

  it('a command with an empty hint renders without the string undefined', () => {
    // clause: COMMAND_PALETTE-2
    const w = mountPalette()
    const fleet = commandEls(w)[2]
    expect(fleet.text()).toContain('Open Fleet')
    expect(fleet.text()).not.toContain('undefined')
  })
})

// T2204 K3 (NFR-P7-12): the input is the palette's one tab stop, so the
// palette traps Tab by refusing it, both ways.
describe('CommandPalette trap (T2204)', () => {
  it.each([false, true])('Tab does not leave the palette (shift: %s)', async (shiftKey) => {
    // clause: COMMAND_PALETTE-5
    const w = mount(CommandPalette, {
      props: { open: true, commands: [{ id: 'c1', label: 'One' }] },
      attachTo: document.body,
    })
    const tab = new KeyboardEvent('keydown', {
      key: 'Tab',
      shiftKey,
      bubbles: true,
      cancelable: true,
    })
    w.get('[data-testid="palette-input"]').element.dispatchEvent(tab)
    expect(tab.defaultPrevented).toBe(true)
    w.unmount()
  })
})
