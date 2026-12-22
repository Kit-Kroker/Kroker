import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { work } from './fixtures'

// T1704: the New work item modal's swarm form (v14 §4.2, the "(Swarm)" rows;
// FR-SWM-001; P:2441-2481; the 40px top of P:5215). Opened on the dashboard
// at /#/work with work.ok, then the New work button and the Swarm card.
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

async function openSwarm(page: Page, width = 1920, height = 1080): Promise<void> {
  page.setDefaultTimeout(5000)
  await openScreen(page, '/#/work', { app: 'dashboard', scenario: work.ok, width, height })
  await page.locator(sid('work-board')).waitFor({ state: 'visible' })
  await page.locator(sid('work-new-btn')).click()
  await page.locator(sid('new-work-modal')).waitFor({ state: 'visible' })
  await page.locator(sid('new-work-mode-swarm')).click()
  await page.locator(sid('swarm-options')).waitFor({ state: 'visible' })
}

async function swarmSweep(page: Page, attempt: Attempt): Promise<void> {
  // every Start swarm press must count its POST; the route lives for the sweep
  let posts = 0
  await page.route('**/api/v1/runs', (route) => {
    posts += 1
    return route.continue()
  })

  // the hook and the role sit on the same element (MODAL-2)
  const dialog = page.locator(sid('new-work-modal'))

  await attempt('the dialog is 760px wide, 40px from the top (P:5215)', async () => {
    const box_ = await box(dialog)
    expect(box_.width, 'the dialog is 760px wide').toBe(760)
    expect(box_.y, 'the swarm form sits 40px down').toBeCloseTo(40, 0)
  })
  await attempt('the shell box holds the form, its parts 12px apart (P:2442)', async () => {
    const shell = page.locator(sid('swarm-options'))
    const style = await shell.evaluate((el) => getComputedStyle(el).padding)
    expect(style, 'the shell pads 14px 16px').toBe('14px 16px')
    await resolvesTo(shell, 'border-radius', 'var(--radius-10)')
    await resolvesTo(shell, 'background-color', 'var(--ground-shell)')
    await resolvesTo(shell, 'border-top-color', 'var(--line)')
    const gaps = await shell.evaluate((el) => {
      const parts = [...el.children].filter(
        (child): child is HTMLElement => child instanceof HTMLElement,
      )
      const gaps: number[] = []
      for (let i = 1; i < parts.length; i += 1) {
        gaps.push(
          parts[i].getBoundingClientRect().top - parts[i - 1].getBoundingClientRect().bottom,
        )
      }
      return gaps
    })
    expect(gaps.length, 'the form has its parts').toBeGreaterThan(0)
    for (const gap of gaps) {
      expect(gap, 'the parts sit 12px apart').toBeCloseTo(12, 0)
    }
  })
  await attempt('the criteria field reads the spec copy (P:2443-2449; FR-SWM-001)', async () => {
    const title = page.locator(sid('swarm-criteria-title'))
    await expect(title).toHaveText('Acceptance criteria')
    await resolvesTo(title, 'font-size', 'var(--text-sm)')
    const titleWeight = await title.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(titleWeight, 'the criteria title is 600').toBe(600)
    await resolvesTo(title, 'color', 'var(--ink-primary)')
    const note = page.locator(sid('swarm-criteria-note'))
    await expect(note).toHaveText(
      'The swarm is done when Kroker or a person verifies every one. Agents only say "done".',
    )
    await resolvesTo(note, 'font-size', 'var(--text-xs)')
    await resolvesTo(note, 'color', 'var(--ink-muted)')
    const number = page.locator(`${sid('swarm-row-1')} span`).first()
    await resolvesTo(number, 'font-family', 'var(--font-mono)')
    await resolvesTo(number, 'color', 'var(--ink-muted)')
    const input = page.locator(sid('swarm-criterion-1'))
    const style = await input.evaluate((el) => getComputedStyle(el).padding)
    expect(style, 'the criterion input pads 6px 9px').toBe('6px 9px')
    await resolvesTo(input, 'border-radius', '7px')
    await resolvesTo(input, 'border-top-color', 'var(--line)')
    await resolvesTo(input, 'background-color', 'var(--ground-raised)')
    await resolvesTo(input, 'font-size', 'var(--text-sm)')
    const remove = page.locator(sid('swarm-remove-1'))
    const removeBox = await box(remove)
    expect(removeBox.width, 'the × is 26px wide').toBe(26)
    expect(removeBox.height, 'the × is 26px tall').toBe(26)
    await resolvesTo(remove, 'border-radius', '6px')
    await resolvesTo(remove, 'border-top-color', 'var(--line)')
    const add = page.locator(sid('swarm-add-criterion'))
    await expect(add).toHaveText('+ Add a criterion')
    const addStyle = await add.evaluate((el) => getComputedStyle(el).padding)
    expect(addStyle, 'the add button pads 4px 10px').toBe('4px 10px')
    await resolvesTo(add, 'border-radius', '6px')
    await resolvesTo(add, 'border-top-style', 'dashed')
    await resolvesTo(add, 'border-top-color', 'var(--line-strong)')
    await resolvesTo(add, 'color', 'var(--ink-secondary)')
    await resolvesTo(add, 'font-size', 'var(--text-xs)')
  })
  await attempt('typing and adding renumber the rows; × removes its row (FR-SWM-001)', async () => {
    await page.locator(sid('swarm-criterion-1')).fill('Every check passes')
    await page.locator(sid('swarm-add-criterion')).click()
    const rows = page.locator('[data-testid^="swarm-row-"]')
    await expect(rows).toHaveCount(2)
    await expect(page.locator(sid('swarm-row-2'))).toBeVisible()
    await expect(page.locator(sid('swarm-row-2'))).toContainText('2')
    await page.locator(sid('swarm-remove-1')).click()
    await expect(rows).toHaveCount(1)
    // the remaining row carries the number 1 and a blank input
    await expect(page.locator(sid('swarm-row-1'))).toContainText('1')
    await expect(page.locator(sid('swarm-criterion-1'))).toHaveValue('')
  })
  await attempt('the roster is three equal cards, Standard pressed (P:2450-2455)', async () => {
    const expected: Array<[string, string, boolean]> = [
      ['swarm-roster-standard', 'Standard roster', true],
      ['swarm-roster-lean', 'Lean roster', false],
      ['swarm-roster-research_heavy', 'Research-heavy', false],
    ]
    const cards: Array<{ hook: string; box_: Awaited<ReturnType<typeof box>> }> = []
    for (const [hook] of expected) {
      cards.push({ hook, box_: await box(page.locator(sid(hook))) })
    }
    for (const [i, card] of cards.entries()) {
      expect(card.box_.width, `roster card ${i + 1} is as wide as the first`).toBeCloseTo(
        cards[0].box_.width,
        0,
      )
      expect(card.box_.y, `roster card ${i + 1} sits in the row`).toBeCloseTo(cards[0].box_.y, 0)
      if (i > 0) {
        expect(
          card.box_.x - (cards[i - 1].box_.x + cards[i - 1].box_.width),
          '6px between the cards',
        ).toBeCloseTo(6, 0)
      }
      const style = await page
        .locator(sid(card.hook))
        .evaluate((el) => getComputedStyle(el).padding)
      expect(style, 'a card pads 8px 10px').toBe('8px 10px')
      await resolvesTo(page.locator(sid(card.hook)), 'border-radius', '8px')
    }
    for (const [hook, label, pressed] of expected) {
      const card = page.locator(sid(hook))
      await expect(card).toHaveAttribute('aria-pressed', String(pressed))
      await expect(card).toHaveText(label)
    }
    const standard = page.locator(sid('swarm-roster-standard'))
    await resolvesTo(standard, 'border-top-color', 'var(--ink-primary)')
    await resolvesTo(standard, 'background-color', 'var(--ground-canvas)')
    for (const hook of ['swarm-roster-lean', 'swarm-roster-research_heavy']) {
      const card = page.locator(sid(hook))
      await resolvesTo(card, 'border-top-color', 'var(--line)')
      await transparentGround(card, `the unpressed ${hook}`)
    }
    const label = page.locator(sid('swarm-roster-standard'))
    await resolvesTo(label, 'font-size', 'var(--text-sm)')
    const labelWeight = await label.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(labelWeight, 'the roster label is 600').toBe(600)
  })
  await attempt('the bounds read three segments in one row (P:2456-2462)', async () => {
    const bounds: Array<[string, string, Array<[string, string, boolean]>]> = [
      [
        'swarm-bound-budget',
        'Budget',
        [
          ['swarm-budget-20', '$20', false],
          ['swarm-budget-40', '$40', true],
          ['swarm-budget-80', '$80', false],
        ],
      ],
      [
        'swarm-bound-claims',
        'Max claims',
        [
          ['swarm-claims-20', '20', false],
          ['swarm-claims-30', '30', true],
          ['swarm-claims-60', '60', false],
        ],
      ],
      [
        'swarm-bound-wall',
        'Wall-clock',
        [
          ['swarm-wall-clock-2', '2h', false],
          ['swarm-wall-clock-4', '4h', true],
          ['swarm-wall-clock-8', '8h', false],
        ],
      ],
    ]
    const groups: Array<Awaited<ReturnType<typeof box>>> = []
    for (const [group, label, buttons] of bounds) {
      // the label is a sibling outside the segmented box (P:2457)
      const k = group.replace('swarm-bound-', '')
      const labelText = page.locator(sid(`swarm-label-${k}`))
      await expect(labelText).toHaveText(label)
      await resolvesTo(labelText, 'font-size', 'var(--text-sm)')
      const labelWeight = await labelText.evaluate((el) => Number(getComputedStyle(el).fontWeight))
      expect(labelWeight, `the ${label} label is 600`).toBe(600)
      const shell = page.locator(sid(group))
      groups.push(await box(shell))
      const style = await shell.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, gap: s.gap }
      })
      expect(style.padding, 'a segment pads 2px').toBe('2px')
      expect(style.gap, '2px between the options').toBe('2px')
      await resolvesTo(shell, 'border-radius', '7px')
      await resolvesTo(shell, 'border-top-color', 'var(--line)')
      for (const [hook, text, pressed] of buttons) {
        const button = page.locator(sid(hook))
        await expect(button).toHaveText(text)
        await expect(button).toHaveAttribute('aria-pressed', String(pressed))
        const buttonStyle = await button.evaluate((el) => getComputedStyle(el).padding)
        expect(buttonStyle, 'an option pads 3px 9px').toBe('3px 9px')
        await resolvesTo(button, 'font-size', 'var(--text-xs)')
        if (pressed) {
          await resolvesTo(button, 'background-color', 'var(--ink-primary)')
          await resolvesTo(button, 'color', 'var(--ink-inverse)')
        } else {
          await transparentGround(button, `the unpressed ${hook}`)
          await resolvesTo(button, 'color', 'var(--ink-secondary)')
        }
      }
    }
    for (let i = 1; i < groups.length; i += 1) {
      expect(groups[i].y, 'the bound groups sit in one row').toBeCloseTo(groups[0].y, 0)
    }
  })
  await attempt('who may join: two pills, internal roles pressed (P:2463-2466)', async () => {
    const label = page.locator(sid('swarm-options')).getByText('Who may join', { exact: true })
    await expect(label).toBeVisible()
    await resolvesTo(label, 'font-size', 'var(--text-sm)')
    const labelWeight = await label.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(labelWeight, 'the join label is 600').toBe(600)
    const internal = page.locator(sid('swarm-join-internal_only'))
    await expect(internal).toHaveText('Internal roles only')
    await expect(internal).toHaveAttribute('aria-pressed', 'true')
    const also = page.locator(sid('swarm-join-also_connected_agents'))
    await expect(also).toHaveText("Also people's connected agents")
    await expect(also).toHaveAttribute('aria-pressed', 'false')
    for (const [hook, pressed] of [
      ['swarm-join-internal_only', true],
      ['swarm-join-also_connected_agents', false],
    ] as const) {
      const pill = page.locator(sid(hook))
      const style = await pill.evaluate((el) => getComputedStyle(el).padding)
      expect(style, 'a pill pads 4px 10px').toBe('4px 10px')
      await resolvesTo(pill, 'border-radius', '6px')
      await resolvesTo(pill, 'border-top-color', 'var(--line)')
      await resolvesTo(pill, 'font-size', 'var(--text-xs)')
      if (pressed) {
        await resolvesTo(pill, 'background-color', 'var(--ink-primary)')
        await resolvesTo(pill, 'color', 'var(--ink-inverse)')
      } else {
        await transparentGround(pill, `the unpressed ${hook}`)
        await resolvesTo(pill, 'color', 'var(--ink-secondary)')
      }
    }
  })
  await attempt('the footnote reads the two sentences of the spec (P:2478-2481)', async () => {
    const note = page.locator(sid('swarm-foot-note'))
    await expect(note).toHaveText(
      'The swarm stops at the first bound reached. A swarm ends at the same merge gate as a chain.',
    )
    await resolvesTo(note, 'font-size', 'var(--text-xs)')
    await resolvesTo(note, 'color', 'var(--ink-muted)')
  })
  await attempt('none of the chain parts; Start swarm on the primary ground (P:2440)', async () => {
    await expect(page.locator(sid('new-work-budget'))).toHaveCount(0)
    await expect(page.locator(sid('new-work-budget-note'))).toHaveCount(0)
    await expect(page.locator(sid('new-work-gates'))).toHaveCount(0)
    const submit = page.locator(sid('new-work-submit'))
    await expect(submit).toHaveText('Start swarm')
    await resolvesTo(submit, 'background-color', 'var(--ink-primary)')
    await resolvesTo(submit, 'color', 'var(--ground-canvas)')
  })
  await attempt('a blank single row refuses Start swarm without a POST (FR-SWM-001)', async () => {
    // the goal is validated first (P:3456), so give the form one before
    // pressing with the single row left blank
    await page.locator(sid('new-work-goal')).fill('Refactor the auth middleware')
    await page.locator(sid('new-work-submit')).click()
    await expect(page.locator(sid('new-work-submit-error'))).toHaveText(
      'Add at least one acceptance criterion.',
    )
    expect(posts, 'no POST reached /runs').toBe(0)
    await expect(page.locator(sid('new-work-modal'))).toBeVisible()
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  const dialog = page.locator(sid('new-work-modal'))
  await attempt(
    'the whole dialog, footer included, fits the small viewport (P:5215; NFR-P7-13)',
    async () => {
      const box_ = await box(dialog)
      expect(box_.width, 'the dialog is still 760px wide').toBe(760)
      expect(box_.y, 'the swarm form sits 40px down').toBeCloseTo(40, 0)
      const viewport = await page.evaluate(() => window.innerHeight)
      const footer = dialog.locator('.footer')
      const footerBox = await box(footer)
      expect(
        footerBox.y + footerBox.height,
        'the footer ends inside the viewport',
      ).toBeLessThanOrEqual(viewport)
      const doc = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }))
      expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    },
  )
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the swarm form', swarmSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`new-swarm: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openSwarm(page, 1280, 800)
      else await openSwarm(page)
      await sweep(page, attempt)
      expect(problems, 'new-swarm gaps').toEqual([])
    })
  }
}
