import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import Modal from './Modal.vue'

const inBody = (
  props: { open: boolean; title: string; size?: 'md' | 'lg' | 'xl'; inline?: boolean },
  slots: Record<string, string> = {},
) =>
  mount(Modal, {
    props,
    slots,
    attachTo: document.body,
  })

describe('Modal', () => {
  it('renders nothing when open is false', () => {
    // clause: MODAL-1
    const w = inBody({ open: false, title: 'Abort the run' })
    expect(w.find('[data-testid="modal-backdrop"]').exists()).toBe(false)
    w.unmount()
  })

  it('renders the backdrop, the labelled dialog, and both slots', () => {
    // clause: MODAL-2
    // clause: MODAL-4
    const w = inBody(
      { open: true, title: 'Abort the run' },
      { default: 'The run stops at the next gate.', footer: 'footer actions' },
    )
    const backdrop = w.find('[data-testid="modal-backdrop"]')
    expect(backdrop.exists()).toBe(true)
    expect(backdrop.classes()).toContain('cmp-modal')
    const dialog = w.find('[role="dialog"]')
    expect(dialog.exists()).toBe(true)
    expect(dialog.attributes('aria-modal')).toBe('true')
    const labelledby = dialog.attributes('aria-labelledby')
    expect(labelledby).toBeTruthy()
    expect(w.find(`#${labelledby}`).text()).toBe('Abort the run')
    expect(dialog.classes()).toContain('cmp-modal-md')
    expect(w.find('.body').text()).toContain('The run stops at the next gate.')
    expect(w.find('.footer').text()).toBe('footer actions')
    w.unmount()
  })

  it('attributes land on the dialog, not on the backdrop', () => {
    // clause: MODAL-2
    const w = mount(Modal, {
      props: { open: true, title: 'Abort the run' },
      attrs: { 'data-testid': 'my-dialog' },
      attachTo: document.body,
    })
    const named = w.find('[data-testid="my-dialog"]')
    expect(named.exists()).toBe(true)
    expect(named.attributes('role')).toBe('dialog')
    expect(named.attributes('aria-modal')).toBe('true')
    const backdrop = w.find('[data-testid="modal-backdrop"]')
    expect(backdrop.exists()).toBe(true)
    expect(backdrop.attributes('role')).toBeUndefined()
    w.unmount()
  })

  it("top sets the backdrop's top padding", () => {
    // clause: MODAL-1
    const w = mount(Modal, {
      props: { open: true, title: 'Abort the run', top: 40 },
      attachTo: document.body,
    })
    const backdrop = w.get('[data-testid="modal-backdrop"]')
    expect((backdrop.element as HTMLElement).style.paddingTop).toBe('40px')
    w.unmount()

    const plain = mount(Modal, {
      props: { open: true, title: 'Abort the run' },
      attachTo: document.body,
    })
    expect(
      (plain.get('[data-testid="modal-backdrop"]').element as HTMLElement).style.paddingTop,
    ).toBe('')
    plain.unmount()
  })

  it('carries the size class for lg', () => {
    // clause: MODAL-2
    const w = inBody({ open: true, title: 't', size: 'lg' })
    expect(w.find('[role="dialog"]').classes()).toContain('cmp-modal-lg')
    w.unmount()
  })

  it('the header title and the close button are present', () => {
    // clause: MODAL-3
    const w = inBody({ open: true, title: 'Abort the run' })
    expect(w.find('.title').text()).toBe('Abort the run')
    const close = w.find('[aria-label="Close"]')
    expect(close.exists()).toBe(true)
    w.unmount()
  })

  it('the close button emits close', async () => {
    // clause: MODAL-5
    const w = inBody({ open: true, title: 't' })
    await w.find('[aria-label="Close"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('Escape emits close', async () => {
    // clause: MODAL-5
    const w = inBody({ open: true, title: 't' })
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('a backdrop click emits close; a click inside the dialog does not', async () => {
    // clause: MODAL-5
    const w = inBody({ open: true, title: 't' }, { default: 'body copy' })
    await w.find('[data-testid="modal-backdrop"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)
    await w.find('[role="dialog"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('focus moves into the dialog on open and returns on close', async () => {
    // clause: MODAL-6
    const before = document.createElement('button')
    before.textContent = 'opener'
    document.body.appendChild(before)
    before.focus()
    expect(document.activeElement).toBe(before)

    const w = inBody({ open: true, title: 't' })
    const dialog = w.find('[role="dialog"]').element
    expect(dialog.contains(document.activeElement)).toBe(true)

    w.unmount()
    expect(document.activeElement).toBe(before)
    before.remove()
  })

  it('inline renders in flow without moving focus', async () => {
    // clause: MODAL-6
    const w = mount(Modal, {
      props: { open: true, title: 't', inline: true },
      slots: { default: 'preview' },
    })
    expect(w.find('[data-testid="modal-backdrop"]').exists()).toBe(true)
    const position = w.find('[data-testid="modal-backdrop"]').attributes('style') ?? ''
    expect(position).toContain('relative')
    expect(document.activeElement).not.toBe(w.find('[aria-label="Close"]').element)
    w.unmount()
  })
})
