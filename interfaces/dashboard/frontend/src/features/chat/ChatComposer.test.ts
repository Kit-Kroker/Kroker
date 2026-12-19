import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ChatComposer from './ChatComposer.vue'

// T1503 (FR-CHT-001) RED: the chat composer. Props: sending: boolean,
// error: string | null. Emits `send` with the RAW text (ChatView validates
// and trims); exposes clear(). Stable hooks: chat-composer (the form),
// chat-composer-input (textarea), chat-composer-send, chat-composer-hint,
// chat-composer-error. The n / 4000 counter is gone.

const mounted: Array<{ unmount(): void }> = []
afterEach(() => {
  for (const w of mounted.splice(0)) w.unmount()
})

function mountComposer(props: { sending?: boolean; error?: string | null } = {}) {
  const wrapper = mount(ChatComposer, {
    props: { sending: false, error: null, ...props },
    attachTo: document.body,
  })
  mounted.push(wrapper)
  return wrapper
}

describe('ChatComposer', () => {
  it('renders the box, the textarea, the send button and the hint', () => {
    const w = mountComposer()
    expect(w.find('[data-testid="chat-composer"]').element.tagName).toBe('FORM')
    expect(w.get('[data-testid="chat-composer-input"]').attributes('aria-label')).toBe('Message')
    expect(w.get('[data-testid="chat-composer-input"]').attributes('placeholder')).toBe(
      'Ask Kroker, or describe the work to start a run…',
    )
    expect(w.get('[data-testid="chat-composer-input"]').attributes('rows')).toBe('2')
    expect(w.get('[data-testid="chat-composer-send"]').text()).toBe('↑')
    expect(w.get('[data-testid="chat-composer-send"]').attributes('aria-label')).toBe('Send')
    expect(w.get('[data-testid="chat-composer-hint"]').text()).toBe('Kroker proposes, you confirm.')
    w.unmount()
    mounted.pop()
  })

  it('renders no n / 4000 counter', () => {
    const w = mountComposer()
    expect(w.get('[data-testid="chat-composer"]').text()).not.toMatch(/\d+\s*\/\s*\d+/)
    w.unmount()
  })

  it('Enter emits send with the raw text; Shift+Enter does not', async () => {
    const w = mountComposer()
    await w.get('[data-testid="chat-composer-input"]').setValue('  keep the raw spacing  ')
    await w
      .get('[data-testid="chat-composer-input"]')
      .trigger('keydown', { key: 'Enter', shiftKey: false })
    expect(w.emitted('send')).toEqual([['  keep the raw spacing  ']])

    await w.get('[data-testid="chat-composer-input"]').setValue('line one')
    await w
      .get('[data-testid="chat-composer-input"]')
      .trigger('keydown', { key: 'Enter', shiftKey: true })
    expect(w.emitted('send')).toHaveLength(1)
    w.unmount()
  })

  it('an empty send emits nothing', async () => {
    const w = mountComposer()
    await w.get('[data-testid="chat-composer-input"]').setValue('   ')
    await w.get('[data-testid="chat-composer-input"]').trigger('keydown', { key: 'Enter' })
    expect(w.emitted('send')).toBeUndefined()
    w.unmount()
  })

  it('clear() empties the textarea', async () => {
    const w = mountComposer()
    await w.get('[data-testid="chat-composer-input"]').setValue('draft')
    const vm = w.vm as unknown as { clear(): void }
    vm.clear()
    expect(
      (w.get('[data-testid="chat-composer-input"]').element as HTMLTextAreaElement).value,
    ).toBe('')
    w.unmount()
  })

  it('the send button disables while sending', () => {
    const w = mountComposer({ sending: true })
    expect(
      (w.get('[data-testid="chat-composer-send"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    w.unmount()
  })

  it('renders the error prop in chat-composer-error', () => {
    const w = mountComposer({ error: 'Write a message before sending.' })
    expect(w.get('[data-testid="chat-composer-error"]').text()).toBe(
      'Write a message before sending.',
    )
    w.unmount()
  })
})
