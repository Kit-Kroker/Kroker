import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import DesignToolbar from './DesignToolbar.vue'

// T1805 RED: the design toolbar (v14 §5.3; FR-FAC-020; P:282-296). Props
// carry the document's state — sha, dirty, failed checks, stacks, origin —
// and the buttons act: undo/redo/save/show-validation emit, Run gates on the
// draft then the errors, the back button returns to the factory.

const SHA = 'sha256:497efd86fd91928395e879ff72f3d9f4d6228eacbc6a8040168d2d2d58ab8360'

async function mountBar(props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/factory', component: { template: '<div />' } },
      { path: '/work', component: { template: '<div />' } },
      { path: '/graphs/:sha?', component: { template: '<div />' } },
    ],
  })
  await router.push('/graphs/x')
  await router.isReady()
  const w = mount(DesignToolbar, {
    props: {
      sha: SHA,
      dirty: false,
      failed: 0,
      canSave: true,
      canUndo: false,
      canRedo: false,
      fromFactory: false,
      ...props,
    },
    global: { plugins: [router] },
  })
  await flushPromises()
  return { w, router }
}

describe('DesignToolbar', () => {
  it('the sha chip names the content and what saving does while dirty', async () => {
    const { w } = await mountBar()
    expect(w.get('[data-testid="design-sha"]').text()).toBe('content_sha 497efd86fd91')
    await w.setProps({ dirty: true })
    expect(w.get('[data-testid="design-sha"]').text()).toBe(
      'content_sha 497efd86fd91 → changes on save',
    )
  })

  it('the draft line carries the dirty state', async () => {
    const { w } = await mountBar({ dirty: true })
    const draft = w.get('[data-testid="design-draft"]')
    expect(draft.attributes('data-dirty')).toBe('true')
    expect(draft.text()).toBe('editing a draft · runs pin a saved version')
    await w.setProps({ dirty: false })
    expect(w.get('[data-testid="design-draft"]').attributes('data-dirty')).toBe('false')
    expect(w.get('[data-testid="design-draft"]').text()).toBe('saved')
  })

  it('undo and redo disable on an empty stack and carry their glyphs and labels', async () => {
    const { w } = await mountBar()
    const undo = w.get('[data-testid="design-undo"]')
    const redo = w.get('[data-testid="design-redo"]')
    expect(undo.text()).toBe('↶')
    expect(redo.text()).toBe('↷')
    expect(undo.attributes('aria-label')).toBe('Undo')
    expect(redo.attributes('aria-label')).toBe('Redo')
    expect((undo.element as HTMLButtonElement).disabled).toBe(true)
    expect((redo.element as HTMLButtonElement).disabled).toBe(true)
    await w.setProps({ canUndo: true, canRedo: true })
    expect((undo.element as HTMLButtonElement).disabled).toBe(false)
    await undo.trigger('click')
    await redo.trigger('click')
    expect(w.emitted('undo')).toHaveLength(1)
    expect(w.emitted('redo')).toHaveLength(1)
  })

  it('the validation button counts the failed checks and asks for the panel', async () => {
    const checking = await mountBar({ failed: null })
    expect(checking.w.get('[data-testid="design-valid"]').text()).toBe('Checking…')
    const valid = await mountBar()
    expect(valid.w.get('[data-testid="design-valid"]').text()).toBe('✓ Valid')
    await valid.w.get('[data-testid="design-valid"]').trigger('click')
    expect(valid.w.emitted('show-validation')).toHaveLength(1)
    const one = await mountBar({ failed: 1 })
    expect(one.w.get('[data-testid="design-valid"]').text()).toBe('✕ 1 error')
    const three = await mountBar({ failed: 3 })
    expect(three.w.get('[data-testid="design-valid"]').text()).toBe('✕ 3 errors')
  })

  it('save exists for a person and emits; an agent principal gets no save', async () => {
    const { w } = await mountBar()
    expect(w.get('[data-testid="design-save"]').text()).toBe('Save version')
    await w.get('[data-testid="design-save"]').trigger('click')
    expect(w.emitted('save')).toHaveLength(1)
    const agent = await mountBar({ canSave: false })
    expect(agent.w.find('[data-testid="design-save"]').exists()).toBe(false)
  })

  it('run gates on the draft first, then on the errors, else it runs', async () => {
    const dirty = await mountBar({ dirty: true })
    await dirty.w.get('[data-testid="design-run"]').trigger('click')
    expect(dirty.w.get('[data-testid="design-run-prompt"]').text()).toBe(
      'Save version before running this graph.',
    )
    expect(dirty.w.emitted('run')).toBeUndefined()

    const invalid = await mountBar({ failed: 2 })
    await invalid.w.get('[data-testid="design-run"]').trigger('click')
    expect(invalid.w.get('[data-testid="design-run-prompt"]').text()).toBe(
      'Fix the validation errors before running.',
    )
    expect(invalid.w.emitted('run')).toBeUndefined()

    const ready = await mountBar()
    await ready.w.get('[data-testid="design-run"]').trigger('click')
    expect(ready.w.emitted('run')).toHaveLength(1)
    expect(ready.w.find('[data-testid="design-run-prompt"]').exists()).toBe(false)
  })

  it('from the factory it offers the simple view back and names the trail', async () => {
    const plain = await mountBar()
    expect(plain.w.find('[data-testid="design-back"]').exists()).toBe(false)
    expect(plain.w.find('[data-testid="design-crumb"]').exists()).toBe(false)

    const { w, router } = await mountBar({ fromFactory: true })
    expect(w.get('[data-testid="design-back"]').text()).toBe('← Simple view')
    expect(w.get('[data-testid="design-crumb"]').text()).toBe('Factory · Pipeline · Detailed')
    await w.get('[data-testid="design-back"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/factory')
  })
})
