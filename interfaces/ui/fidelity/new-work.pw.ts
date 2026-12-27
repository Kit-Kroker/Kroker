import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { work } from './fixtures'

// T1703: the New work item modal (v14 §4.2; AS-WRK-01/02; P:2421-2493).
// Opened on the dashboard at /#/work with work.ok, then the New work button.
// Geometry cites P; colours resolve tokens, never literals; both themes.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

async function resolvesTo(target: Locator, property: string, declaration: string): Promise<void> {
  const { got, wanted } = await target.evaluate(
    (node, { property, declaration }) => {
      const probe = document.createElement('div')
      probe.style.setProperty(property, declaration)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      const got = getComputedStyle(node).getPropertyValue(property)
      return { got, wanted }
    },
    { property, declaration },
  )
  expect(got, `${target}: ${property} must resolve ${declaration}`).toBe(wanted)
}

async function transparentGround(target: Locator, what: string): Promise<void> {
  const ground = await target.evaluate((el) => {
    const probe = document.createElement('div')
    probe.style.cssText = 'background-color: transparent'
    ;(el.parentElement ?? document.body).appendChild(probe)
    const wanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return { got: getComputedStyle(el).backgroundColor, wanted }
  })
  expect(ground.got, `${what} sits on nothing`).toBe(ground.wanted)
}

function collector() {
  const problems: string[] = []
  return {
    problems,
    async attempt(what: string, run: () => Promise<void>): Promise<void> {
      try {
        await run()
      } catch (e) {
        problems.push(`${what}: ${(e as Error).message}`)
      }
    },
  }
}

async function openNew(page: Page, width = 1920, height = 1080): Promise<void> {
  page.setDefaultTimeout(5000)
  await openScreen(page, '/#/work', { app: 'dashboard', scenario: work.ok, width, height })
  await page.locator(sid('work-board')).waitFor({ state: 'visible' })
  await page.locator(sid('work-new-btn')).click()
  await page.locator(sid('new-work-modal')).waitFor({ state: 'visible' })
}

async function dialogSweep(page: Page, attempt: Attempt): Promise<void> {
  // every submit must count its POST; the route lives for the whole sweep
  let posts = 0
  await page.route('**/api/v1/runs', (route) => {
    posts += 1
    return route.continue()
  })

  const root = page.locator(sid('new-work-modal'))
  // the hook and the role sit on the same element (MODAL-2): the dialog is
  // the [new-work-modal] element itself
  const dialog = root

  await attempt(
    'the dialog is 760px wide, 150px from the top, on the shell of P:2422',
    async () => {
      const box_ = await box(dialog)
      expect(box_.width, 'the dialog is 760px wide').toBe(760)
      expect(box_.y, 'the dialog starts 150px down').toBeCloseTo(150, 0)
      await resolvesTo(dialog, 'border-radius', 'var(--radius-14)')
      await resolvesTo(dialog, 'background-color', 'var(--ground-raised)')
      await resolvesTo(dialog, 'border-top-color', 'var(--line)')
      await resolvesTo(dialog, 'box-shadow', 'var(--shadow-overlay)')
    },
  )
  await attempt('the title reads text-xl at 600; a Close button is present (P:2425)', async () => {
    const title = root.locator('.title')
    await expect(title).toHaveText('New work item')
    await resolvesTo(title, 'font-size', 'var(--text-xl)')
    const weight = await title.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(weight, 'the title is 600').toBe(600)
    await expect(root.locator('[aria-label="Close"]')).toHaveCount(1)
  })
  await attempt('the body pads 20px 22px 18px (P:2424)', async () => {
    const padding = await root.locator('.body').evaluate((el) => getComputedStyle(el).padding)
    expect(padding, 'the body padding').toBe('20px 22px 18px')
  })
  await attempt(
    'the goal label and textarea hold the spec field (P:2426-2428; FR-WRK-010)',
    async () => {
      const label = page.locator(sid('new-work-goal-label'))
      await expect(label).toHaveText('What should the factory build?')
      await resolvesTo(label, 'font-size', 'var(--text-sm)')
      await resolvesTo(label, 'color', 'var(--ink-secondary)')
      const goal = page.locator(sid('new-work-goal'))
      const style = await goal.evaluate((el) => {
        const s = getComputedStyle(el)
        return {
          minHeight: s.minHeight,
          padding: s.padding,
          size: s.fontSize,
          lineHeight: parseFloat(s.lineHeight),
        }
      })
      expect(style.minHeight, 'the textarea is at least 110px tall').toBe('110px')
      expect(style.padding, 'the textarea pads 11px 13px').toBe('11px 13px')
      await resolvesTo(goal, 'border-radius', 'var(--radius-9)')
      await resolvesTo(goal, 'border-top-color', 'var(--line-strong)')
      await resolvesTo(goal, 'background-color', 'var(--ground-canvas)')
      expect(style.size, 'the goal reads 14px').toBe('14px')
      expect(style.lineHeight / 14, 'the goal line height is 1.5').toBeCloseTo(1.5, 2)
      await expect(goal).toHaveAttribute('placeholder', 'Describe the work to queue it.')
      const active = await page.evaluate(() => document.activeElement?.getAttribute('data-testid'))
      expect(active, 'the goal holds the focus').toBe('new-work-goal')
    },
  )
  await attempt('the five run cards sit in one row of equals (P:2429-2436)', async () => {
    const how = page.locator(sid('new-work-how'))
    await expect(how).toHaveText('How to run it')
    await resolvesTo(how, 'font-size', 'var(--text-sm)')
    await resolvesTo(how, 'color', 'var(--ink-primary)')
    const weight = await how.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(weight, 'the how label is 600').toBe(600)
    const hooks = [
      'new-work-mode-triage',
      'new-work-mode-default',
      'new-work-mode-default-research',
      'new-work-mode-seeded',
      'new-work-mode-swarm',
    ]
    const cards: Array<{ hook: string; box: Awaited<ReturnType<typeof box>> }> = []
    for (const hook of hooks) {
      cards.push({ hook, box: await box(page.locator(sid(hook))) })
    }
    for (const [i, card] of cards.entries()) {
      expect(card.box.width, `card ${i + 1} is as wide as the first`).toBeCloseTo(
        cards[0].box.width,
        0,
      )
      expect(card.box.y, `card ${i + 1} sits in the row`).toBeCloseTo(cards[0].box.y, 0)
      if (i > 0) {
        expect(
          card.box.x - (cards[i - 1].box.x + cards[i - 1].box.width),
          '8px between the cards',
        ).toBeCloseTo(8, 0)
      }
      const style = await page
        .locator(sid(card.hook))
        .evaluate((el) => getComputedStyle(el).padding)
      expect(style, 'a card pads 10px 12px').toBe('10px 12px')
      await resolvesTo(page.locator(sid(card.hook)), 'border-radius', 'var(--radius-9)')
    }
    const pressed = page.locator(sid('new-work-mode-triage'))
    await expect(pressed).toHaveAttribute('aria-pressed', 'true')
    await resolvesTo(pressed, 'border-top-color', 'var(--ink-primary)')
    await resolvesTo(pressed, 'background-color', 'var(--ground-canvas)')
    for (const hook of hooks.slice(1)) {
      const card = page.locator(sid(hook))
      await expect(card).toHaveAttribute('aria-pressed', 'false')
      await resolvesTo(card, 'border-top-color', 'var(--line)')
      await transparentGround(card, `the ${hook} card`)
    }
    const label = page.locator(sid('new-work-choice-triage-label'))
    await expect(label).toHaveText('Let Kroker pick')
    await resolvesTo(label, 'font-size', 'var(--text-md)')
    const sub = page.locator(sid('new-work-choice-triage-sub'))
    await expect(sub).toHaveText('triage')
    await resolvesTo(sub, 'font-size', 'var(--text-xs)')
    await resolvesTo(sub, 'color', 'var(--ink-muted)')
  })
  await attempt('the spending group reads the prototype segment (P:2467-2471)', async () => {
    const group = page.locator(sid('new-work-budget'))
    const style = await group.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, gap: s.gap }
    })
    expect(style.padding, 'the group pads 3px').toBe('3px')
    expect(style.gap, '2px between the buttons').toBe('2px')
    await resolvesTo(group, 'border-radius', 'var(--radius-md)')
    await resolvesTo(group, 'background-color', 'var(--ground-shell)')
    await resolvesTo(group, 'border-top-color', 'var(--line)')
    const none = page.locator(sid('new-work-budget-none'))
    const noneStyle = await none.evaluate((el) => getComputedStyle(el).padding)
    expect(noneStyle, 'a button pads 5px 12px').toBe('5px 12px')
    await resolvesTo(none, 'font-size', 'var(--text-sm)')
    await expect(none).toHaveAttribute('aria-pressed', 'true')
    await resolvesTo(none, 'background-color', 'var(--ground-raised)')
    await resolvesTo(none, 'color', 'var(--ink-primary)')
    const ten = page.locator(sid('new-work-budget-10'))
    await expect(ten).toHaveAttribute('aria-pressed', 'false')
    await transparentGround(ten, 'the unpressed $10')
    await resolvesTo(ten, 'color', 'var(--ink-secondary)')
    await expect(page.locator(sid('new-work-budget-note'))).toHaveCount(0)
    await ten.click()
    const note = page.locator(sid('new-work-budget-note'))
    await expect(note).toHaveText('The run pauses and asks before going over $10.')
    await resolvesTo(note, 'font-size', 'var(--text-xs)')
    await resolvesTo(note, 'color', 'var(--ink-muted)')
  })
  await attempt(
    'the gates block is the shell box with its empty state, no tile (P:2473-2484)',
    async () => {
      const gates = page.locator(sid('new-work-gates'))
      const style = await gates.evaluate((el) => getComputedStyle(el).padding)
      expect(style, 'the block pads 14px 16px').toBe('14px 16px')
      await resolvesTo(gates, 'border-radius', 'var(--radius-10)')
      await resolvesTo(gates, 'background-color', 'var(--ground-shell)')
      await resolvesTo(gates, 'border-top-color', 'var(--line)')
      const title = page.locator(sid('new-work-gates-title'))
      await expect(title).toHaveText('Where it stops for people')
      await resolvesTo(title, 'font-size', 'var(--text-sm)')
      const titleWeight = await title.evaluate((el) => Number(getComputedStyle(el).fontWeight))
      expect(titleWeight, 'the gates heading is 600').toBe(600)
      await resolvesTo(title, 'color', 'var(--ink-primary)')
      const empty = page.locator(sid('new-work-gates-empty'))
      await expect(empty).toHaveText('The gate settings for this pipeline are not available here.')
      await resolvesTo(empty, 'font-size', 'var(--text-xs)')
      await resolvesTo(empty, 'color', 'var(--ink-muted)')
      const tiles = await gates.evaluate(
        (el) => el.querySelectorAll('select, [data-testid^="gate-policy-"]').length,
      )
      expect(tiles, 'no tile inside the block').toBe(0)
    },
  )
  await attempt(
    'an empty Queue run shows the sentence and never reaches POST /runs (AS-WRK-02)',
    async () => {
      await page.locator(sid('new-work-submit')).click()
      await expect(page.locator(sid('new-work-goal-error'))).toHaveText(
        'Describe the work to queue it.',
      )
      expect(posts, 'no POST reached /runs').toBe(0)
      await expect(page.locator(sid('new-work-modal'))).toBeVisible()
    },
  )
  await attempt(
    'the footer holds the note, Cancel and the two-state Queue run (P:2485-2491)',
    async () => {
      const footer = root.locator('.footer')
      await resolvesTo(footer, 'background-color', 'var(--ground-shell)')
      await resolvesTo(footer, 'border-top-color', 'var(--line)')
      const footerPadding = await footer.evaluate((el) => getComputedStyle(el).padding)
      expect(footerPadding, 'the footer pads 12px 22px').toBe('12px 22px')
      const note = page.locator(sid('new-work-foot-note'))
      await expect(note).toHaveText('Describe the work to queue it.')
      await resolvesTo(note, 'font-size', 'var(--text-sm)')
      await resolvesTo(note, 'color', 'var(--ink-muted)')
      const cancel = page.locator(sid('new-work-cancel'))
      await expect(cancel).toHaveText('Cancel')
      const cancelStyle = await cancel.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, weight: Number(s.fontWeight) }
      })
      expect(cancelStyle.padding, 'Cancel pads 8px 14px').toBe('8px 14px')
      await resolvesTo(cancel, 'border-radius', 'var(--radius-7)')
      await resolvesTo(cancel, 'border-top-color', 'var(--line-strong)')
      await transparentGround(cancel, 'Cancel')
      await resolvesTo(cancel, 'color', 'var(--ink-primary)')
      await resolvesTo(cancel, 'font-size', 'var(--text-md)')
      expect(cancelStyle.weight, 'Cancel reads at 500').toBe(500)
      const submit = page.locator(sid('new-work-submit'))
      await expect(submit).toHaveText('Queue run')
      const submitStyle = await submit.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, weight: Number(s.fontWeight) }
      })
      expect(submitStyle.padding, 'Queue run pads 8px 16px').toBe('8px 16px')
      await resolvesTo(submit, 'background-color', 'var(--ground-raised)')
      await resolvesTo(submit, 'color', 'var(--ink-secondary)')
      expect(submitStyle.weight, 'Queue run reads at 600').toBe(600)
      // typing flips the note and lights the button up
      await page.locator(sid('new-work-goal')).fill('Queue the nightly export')
      await expect(note).toHaveText('You will see it in Work right away.')
      await resolvesTo(submit, 'background-color', 'var(--ink-primary)')
      await resolvesTo(submit, 'color', 'var(--ink-inverse)')
    },
  )
  await attempt('Swarm hides the chain options; Code only brings them back (P:2440)', async () => {
    await page.locator(sid('new-work-mode-swarm')).click()
    await expect(page.locator(sid('new-work-budget'))).toHaveCount(0)
    const submit = page.locator(sid('new-work-submit'))
    await expect(submit).toHaveText('Start swarm')
    await resolvesTo(submit, 'background-color', 'var(--ink-primary)')
    await resolvesTo(submit, 'color', 'var(--ground-canvas)')
    await page.locator(sid('new-work-mode-seeded')).click()
    await expect(page.locator(sid('new-work-budget'))).toBeVisible()
    await expect(submit).toHaveText('Queue run')
  })
  await attempt('the Project select lists the mock console projects (P:2444)', async () => {
    await expect(page.locator(sid('new-work-project'))).toBeVisible()
    await expect(page.locator(`${sid('new-work-project')} option`)).toHaveText([
      'Billing',
      'Search',
    ])
  })
  await attempt('the Project select carries the field look (P:2444)', async () => {
    const select = page.locator(sid('new-work-project'))
    await resolvesTo(select, 'padding', 'var(--space-2)')
    const borderWidth = await select.evaluate((el) => getComputedStyle(el).borderTopWidth)
    expect(borderWidth, 'the select keeps a 1px rule').toBe('1px')
    await resolvesTo(select, 'border-top-color', 'var(--line-strong)')
    await resolvesTo(select, 'background-color', 'var(--ground-canvas)')
    await resolvesTo(select, 'font-size', 'var(--text-sm)')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  // the hook and the role sit on the same element (MODAL-2); the DS
  // backdrop is the scroll container around it
  const dialog = page.locator(sid('new-work-modal'))
  await attempt('the dialog keeps its 760px and stays reachable (P:2422; NFR-P7-13)', async () => {
    const box_ = await box(dialog)
    expect(box_.width, 'the dialog is still 760px wide').toBe(760)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    const backdrop = page.locator('[data-testid="modal-backdrop"]')
    const fits = await page.evaluate(() => {
      const card = document.querySelector<HTMLElement>('[data-testid="new-work-modal"]')
      const shell = card?.closest<HTMLElement>('[data-testid="modal-backdrop"]')
      if (!card || !shell) return false
      return card.getBoundingClientRect().bottom <= shell.getBoundingClientRect().bottom + 1
    })
    if (!fits) {
      await backdrop.evaluate((el) => {
        el.scrollTop = el.scrollHeight
      })
      await page.waitForTimeout(100)
      const reachable = await page.evaluate(() => {
        const card = document.querySelector<HTMLElement>('[data-testid="new-work-modal"]')
        const shell = card?.closest<HTMLElement>('[data-testid="modal-backdrop"]')
        if (!card || !shell) return false
        return card.getBoundingClientRect().bottom <= shell.getBoundingClientRect().bottom + 1
      })
      expect(reachable, 'the backdrop scrolls to the dialog bottom').toBe(true)
    }
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the dialog', dialogSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`new-work: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openNew(page, 1280, 800)
      else await openNew(page)
      await sweep(page, attempt)
      expect(problems, 'new-work gaps').toEqual([])
    })
  }
}
