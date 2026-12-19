import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import HomeComposer from './HomeComposer.vue'

// T1502 (FR-HOME-004) RED: the composer owns the text and the pill state
// and hands the send up. Props: submitting: boolean, error: string | null.
// Emits `send` with { text (trimmed), run, graph, mode, budget } and
// `empty` instead of `send` when the text trims to nothing. Stable hooks:
// home-starter-<n> (0..4), home-attach, home-run-pill, home-graph-pill,
// home-mode-pill, home-budget-pill, home-composer-input (a textarea),
// home-composer-submit, home-composer-hint, home-composer-error.
// Payload enum names here follow the old composer's state vocabulary
// ('auto' | 'default' | 'default-research' | 'seeded',
// 'build' | 'plan_first', 'none' | '10' | '20').

const mounted: Array<{ unmount(): void }> = []

afterEach(() => {
  for (const w of mounted.splice(0)) w.unmount()
})

function mountComposer(props: { submitting?: boolean; error?: string | null } = {}) {
  const wrapper = mount(HomeComposer, {
    props: { submitting: false, error: null, ...props },
    attachTo: document.body,
  })
  mounted.push(wrapper)
  return wrapper
}

/** The pill label without the trailing caret span. */
const label = (pill: { text(): string }) => pill.text().replace('⌄', '')

describe('HomeComposer', () => {
  it('renders five starters, the pills, the hint, and the send affordances', () => {
    const w = mountComposer()
    const labels = ['Fix a bug', 'Add a feature', 'Write tests', 'Refactor', 'Sweep dead code']
    labels.forEach((label, n) => {
      expect(w.find(`[data-testid="home-starter-${n}"]`).text()).toContain(label)
    })
    expect(w.find('[data-testid="home-run-pill"]').text()).toContain('Chain · graph')
    expect(label(w.find('[data-testid="home-graph-pill"]'))).toBe('Auto graph')
    expect(label(w.find('[data-testid="home-mode-pill"]'))).toBe('Build')
    expect(label(w.find('[data-testid="home-budget-pill"]'))).toBe('no budget')
    expect(w.get('[data-testid="home-attach"]').attributes('aria-label')).toBe(
      'Attach an issue, file or screenshot',
    )
    expect(w.get('[data-testid="home-composer-submit"]').attributes('aria-label')).toBe(
      'Start chat',
    )
    expect(w.find('[data-testid="home-composer-input"]').attributes('aria-label')).toBe(
      'Describe the work',
    )
    expect(w.get('[data-testid="home-composer-hint"]').text()).toBe(
      'Triage picks the graph · you are asked at HARD gates, clarify questions and tool escalations · Enter starts a chat, you confirm the run',
    )
    w.unmount()
    mounted.pop()
  })

  it('a starter fills the textarea and focuses it with the caret at the end', async () => {
    const w = mountComposer()
    await w.get('[data-testid="home-starter-0"]').trigger('click')
    const input = w.get('[data-testid="home-composer-input"]')
    expect((input.element as HTMLTextAreaElement).value).toBe('Fix: ')
    expect(document.activeElement).toBe(input.element)
    expect((input.element as HTMLTextAreaElement).selectionStart).toBe('Fix: '.length)
    await w.get('[data-testid="home-starter-4"]').trigger('click')
    expect((input.element as HTMLTextAreaElement).value).toBe('Remove dead code in ')
  })

  it('send emits the trimmed chain payload with the display-only pill state', async () => {
    const w = mountComposer()
    await w.get('[data-testid="home-composer-input"]').setValue('  fix the login bug  ')
    await w.get('[data-testid="home-composer-submit"]').trigger('click')
    expect(w.emitted('send')).toEqual([
      [{ text: 'fix the login bug', run: 'chain', graph: 'auto', mode: 'build', budget: 'none' }],
    ])
  })

  it('the graph cycles through the shipped names and updates its title', async () => {
    const w = mountComposer()
    const pill = w.get('[data-testid="home-graph-pill"]')
    await pill.trigger('click')
    expect(label(pill)).toBe('default')
    expect(pill.attributes('title')).toBe('Graph: default · click to change')
    await pill.trigger('click')
    expect(label(pill)).toBe('default-research')
    await pill.trigger('click')
    expect(label(pill)).toBe('seeded')
    await pill.trigger('click')
    expect(label(pill)).toBe('Auto graph')
    expect(pill.attributes('title')).toBe('Graph: triage decides · click to choose one')

    // the cycle state reaches the send payload
    await pill.trigger('click')
    await w.get('[data-testid="home-composer-input"]').setValue('go')
    await w.get('[data-testid="home-composer-submit"]').trigger('click')
    expect((w.emitted('send')?.[0]?.[0] as { graph: string }).graph).toBe('default')
  })

  it('the mode toggles and the budget cycles', async () => {
    const w = mountComposer()
    const mode = w.get('[data-testid="home-mode-pill"]')
    await mode.trigger('click')
    expect(label(mode)).toBe('Plan first')
    expect(mode.attributes('title')).toBe('Stops at gate.plan for your review before any code')

    const budget = w.get('[data-testid="home-budget-pill"]')
    await budget.trigger('click')
    expect(label(budget)).toBe('budget $10')

    // the pill state reaches the send payload
    await w.get('[data-testid="home-composer-input"]').setValue('go')
    await w.get('[data-testid="home-composer-submit"]').trigger('click')
    const payload = w.emitted('send')?.[0]?.[0] as { mode: string; budget: string }
    expect(payload.mode).toBe('plan_first')
    expect(payload.budget).toBe('10')

    await budget.trigger('click')
    expect(label(budget)).toBe('budget $20')
    await budget.trigger('click')
    expect(label(budget)).toBe('no budget')
  })

  it('swarm hides the display-only pills and hands the goal up as run swarm', async () => {
    const w = mountComposer()
    await w.get('[data-testid="home-run-pill"]').trigger('click')
    expect(w.get('[data-testid="home-run-pill"]').text()).toContain('Swarm · goal')
    expect(w.find('[data-testid="home-graph-pill"]').exists()).toBe(false)
    expect(w.find('[data-testid="home-mode-pill"]').exists()).toBe(false)
    expect(w.find('[data-testid="home-budget-pill"]').exists()).toBe(false)
    expect(w.get('[data-testid="home-composer-hint"]').text()).toBe(
      'Enter opens New work item on Swarm with this goal · nothing starts until Start swarm',
    )

    await w.get('[data-testid="home-composer-input"]').setValue('  sweep the docs  ')
    await w.get('[data-testid="home-composer-submit"]').trigger('click')
    expect(w.emitted('send')?.[0]?.[0]).toMatchObject({ text: 'sweep the docs', run: 'swarm' })
  })

  it('an empty send emits empty, never send', async () => {
    const w = mountComposer()
    await w.get('[data-testid="home-composer-submit"]').trigger('click')
    expect(w.emitted('send')).toBeUndefined()
    expect(w.emitted('empty')).toHaveLength(1)

    await w.get('[data-testid="home-composer-input"]').setValue('   ')
    await w.get('[data-testid="home-composer-submit"]').trigger('click')
    expect(w.emitted('send')).toBeUndefined()
    expect(w.emitted('empty')).toHaveLength(2)
  })

  it('Enter sends; Shift+Enter does not', async () => {
    const w = mountComposer()
    await w.get('[data-testid="home-composer-input"]').setValue('hi')
    await w.get('[data-testid="home-composer-input"]').trigger('keydown', { key: 'Enter' })
    expect(w.emitted('send')).toHaveLength(1)

    await w.get('[data-testid="home-composer-input"]').setValue('line one')
    await w
      .get('[data-testid="home-composer-input"]')
      .trigger('keydown', { key: 'Enter', shiftKey: true })
    expect(w.emitted('send')).toHaveLength(1)
  })

  it('renders the error prop under the box', () => {
    const w = mountComposer({ error: 'The chat thread could not be created.' })
    expect(w.get('[data-testid="home-composer-error"]').text()).toBe(
      'The chat thread could not be created.',
    )
  })
})
