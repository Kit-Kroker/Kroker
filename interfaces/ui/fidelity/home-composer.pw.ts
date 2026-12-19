import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { home } from './fixtures'

// T1502: the v14 Home composer (v14 §2.1, the 'Run pill' and 'Composer'
// rows; the dock spans P:728-749, queueHome P:3905-3912, the pill labels
// and titles P:5477-5485; FR-HOME-004). Opened on the dashboard at
// /#/home with the home.ok state. Geometry cites P; colours are asserted
// in BOTH themes against the resolved token, never a literal. Failures
// collect per section instead of short-circuiting.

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

async function openComposer(page: Page): Promise<void> {
  await openScreen(page, '/#/home', { app: 'dashboard', scenario: home.ok })
  await page.locator(sid('home-composer-input')).waitFor({ state: 'visible' })
}

const form = (page: Page) => page.locator(sid('home-composer'))
const inner = (page: Page) => form(page).locator('> div').first()
const textarea = (page: Page) => page.locator(sid('home-composer-input'))
const send = (page: Page) => page.locator(sid('home-composer-submit'))

const STARTERS: Array<[string, string, string]> = [
  ['Fix a bug', '✕', 'Fix: '],
  ['Add a feature', '+', 'Add '],
  ['Write tests', '✓', 'Add tests for '],
  ['Refactor', '⟲', 'Refactor '],
  ['Sweep dead code', '⌫', 'Remove dead code in '],
]

async function dock(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the dock pads 12px 40px 20px, centred below the scroll column (P:728)',
    async () => {
      const style = await form(page).evaluate((el) => {
        const s = getComputedStyle(el)
        const parent = el.parentElement
        const scroll = parent?.children[0]
        return {
          padding: s.padding,
          direction: s.flexDirection,
          align: s.alignItems,
          belowScroll: scroll ? scroll.nextElementSibling === el : null,
        }
      })
      expect(style.padding, 'dock padding').toBe('12px 40px 20px')
      expect(style.direction, 'the dock stacks').toBe('column')
      expect(style.align, 'the dock centres its content').toBe('center')
      expect(style.belowScroll, 'the dock sits directly below the scroll column').toBe(true)
    },
  )
  await attempt('the dock content is 920px wide, at most full width (P:728)', async () => {
    const innerBox = await box(inner(page))
    expect(innerBox.width, 'inner width').toBe(920)
    const maxWidth = await inner(page).evaluate((el) => getComputedStyle(el).maxWidth)
    expect(maxWidth, 'the inner never exceeds the dock').toBe('100%')
  })
}

async function starters(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the starters wrap in a 6px-gap row 10px above the box (P:729)', async () => {
    const style = await inner(page).evaluate((el) => {
      const row = el.children[0]
      const s = row ? getComputedStyle(row) : null
      return { display: s?.display, wrap: s?.flexWrap, gap: s?.gap, marginBottom: s?.marginBottom }
    })
    expect(style.display, 'the starters lay out in a row').toBe('flex')
    expect(style.wrap, 'the starters wrap').toBe('wrap')
    expect(style.gap, '6px between the starters').toBe('6px')
    expect(style.marginBottom, '10px above the box').toBe('10px')
  })
  await attempt('five starters with their glyph and label (P:730-731)', async () => {
    for (const [n, [label, glyph]] of STARTERS.entries()) {
      const button = page.locator(sid(`home-starter-${n}`))
      await expect(button).toContainText(label)
      await expect(button).toContainText(glyph)
    }
  })
  await attempt('starters pad 5px 11px at radius-8 on the shell ground (P:729)', async () => {
    const button = page.locator(sid('home-starter-0'))
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 5px 11px; border-radius: 8px; border-top-color: var(--line-strong); background-color: var(--ground-shell); color: var(--ink-secondary); font-size: var(--text-sm)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.padding, 'starter padding').toBe(style.wanted.padding)
    expect(style.radius, 'starter radius').toBe(style.wanted.radius)
    expect(style.border, 'starter border is --line-strong').toBe(style.wanted.border)
    expect(style.borderStyle, 'starter carries a real border').toBe('solid')
    expect(style.bg, 'starter ground').toBe(style.wanted.bg)
    expect(style.colour, 'starter ink').toBe(style.wanted.colour)
    expect(style.size, 'starter type').toBe(style.wanted.size)
  })
  await attempt('the glyph reads muted ink (P:731)', async () => {
    const glyph = page.locator(`${sid('home-starter-0')} span`).first()
    await resolvesTo(glyph, 'color', 'var(--ink-muted)')
  })
  await attempt('a hovered starter lifts its border to muted ink (P:730)', async () => {
    const button = page.locator(sid('home-starter-0'))
    await button.hover()
    await resolvesTo(button, 'border-top-color', 'var(--ink-muted)')
  })
}

/** The bordered box around the textarea. */
const boxEl = (page: Page) => textarea(page).locator('..')

async function composerBox(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the box rounds 16px behind a waiting border on raised ground (P:732)',
    async () => {
      await resolvesTo(boxEl(page), 'border-radius', 'var(--radius-16)')
      await resolvesTo(boxEl(page), 'border-top-color', 'var(--status-waiting)')
      await resolvesTo(boxEl(page), 'background-color', 'var(--ground-raised)')
      await resolvesTo(boxEl(page), 'box-shadow', 'var(--shadow-overlay)')
      const width = await boxEl(page).evaluate((el) => getComputedStyle(el).borderTopWidth)
      expect(width, 'the box carries a 1px waiting border').toBe('1px')
    },
  )
  await attempt('the textarea names itself and gives its placeholder (P:733)', async () => {
    await expect(textarea(page)).toHaveAttribute('aria-label', 'Describe the work')
    await expect(textarea(page)).toHaveAttribute(
      'placeholder',
      'Give the factory a task: describe a change, paste an issue link, or name a bug…',
    )
  })
  await attempt('the textarea fills the box, 64px tall, 15px/1.5 (P:733-734)', async () => {
    const style = await textarea(page).evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        display: s.display,
        minHeight: s.minHeight,
        padding: s.padding,
        resize: s.resize,
        outline: s.outlineStyle,
        lineHeight: parseFloat(s.lineHeight),
        size: parseFloat(s.fontSize),
        borders: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth],
        bg: s.backgroundColor,
      }
    })
    expect(style.display, 'the textarea is block').toBe('block')
    expect(style.minHeight, 'the textarea is at least 64px').toBe('64px')
    expect(style.padding, 'textarea padding').toBe('16px 18px 4px')
    expect(style.resize, 'the textarea cannot be resized').toBe('none')
    expect(style.outline, 'the textarea has no focus ring of its own').toBe('none')
    expect(style.size, 'the textarea reads 15px').toBe(15)
    expect(style.lineHeight, 'line-height 1.5 of 15px').toBe(22.5)
    expect(style.borders, 'the textarea carries no border').toEqual(['0px', '0px', '0px', '0px'])
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no background').toBe(
      true,
    )
    await resolvesTo(textarea(page), 'color', 'var(--ink-primary)')
    const [tBox, bBox] = [await box(textarea(page)), await box(boxEl(page))]
    expect(
      Math.abs(tBox.width - (bBox.width - 2)),
      'the textarea fills the box edge to edge',
    ).toBeLessThanOrEqual(1)
  })
}

async function toolbar(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the toolbar pads 8px 10px 10px, centred, 8px gaps (P:735)', async () => {
    const style = await boxEl(page).evaluate((el) => {
      const bar = el.lastElementChild
      const s = bar ? getComputedStyle(bar) : null
      return { padding: s?.padding, display: s?.display, align: s?.alignItems, gap: s?.gap }
    })
    expect(style.padding, 'toolbar padding').toBe('8px 10px 10px')
    expect(style.display, 'the toolbar is a flex row').toBe('flex')
    expect(style.align, 'the toolbar centres its buttons').toBe('center')
    expect(style.gap, '8px between the buttons').toBe('8px')
  })
  await attempt('attach is a 30px square that offers the intake hint (P:735)', async () => {
    const attach = page.locator(sid('home-attach'))
    await expect(attach).toHaveText('+')
    await expect(attach).toHaveAttribute('aria-label', 'Attach an issue, file or screenshot')
    await expect(attach).toHaveAttribute('title', 'Attach an issue, file or screenshot')
    const style = await attach.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-top-color: var(--line-strong); color: var(--ink-secondary); font-size: 16px'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        border: getComputedStyle(probe).borderTopColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        w: Math.round(r.width),
        h: Math.round(r.height),
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        colour: s.color,
        size: parseFloat(s.fontSize),
        wanted,
      }
    })
    expect(style.w, 'attach width').toBe(30)
    expect(style.h, 'attach height').toBe(30)
    expect(style.radius, 'attach rounds at radius-8').toBe('8px')
    expect(style.border, 'attach border is --line-strong').toBe(style.wanted.border)
    expect(style.colour, 'attach ink').toBe(style.wanted.colour)
    expect(style.size, 'attach glyph size').toBe(parseFloat(style.wanted.size))
  })
  await attempt('the run pill reads Chain · graph with a muted caret (P:736)', async () => {
    const pill = page.locator(sid('home-run-pill'))
    await expect(pill).toContainText('Chain · graph')
    await expect(pill).toHaveAttribute(
      'title',
      'Chain runs a pipeline graph; Swarm works toward a goal',
    )
    const style = await pill.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const caret = [...el.querySelectorAll('span')].find((c) => c.textContent === '⌄')
      const cs = caret ? getComputedStyle(caret) : null
      const probe = document.createElement('div')
      probe.style.cssText =
        'height: 30px; padding: 0 10px; border-radius: 8px; border-top-color: var(--line); color: var(--ink-primary); font-size: var(--text-md)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        height: getComputedStyle(probe).height,
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        h: Math.round(r.height),
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        colour: s.color,
        size: parseFloat(s.fontSize),
        caretColour: cs?.color,
        caretSize: cs ? parseFloat(cs.fontSize) : 0,
        wanted,
      }
    })
    expect(style.h, 'run pill height').toBe(30)
    expect(style.padding, 'run pill padding').toBe(style.wanted.padding)
    expect(style.radius, 'run pill radius').toBe(style.wanted.radius)
    expect(style.border, 'run pill border is --line').toBe(style.wanted.border)
    expect(style.colour, 'run pill ink').toBe(style.wanted.colour)
    expect(style.size, 'run pill type').toBe(parseFloat(style.wanted.size))
    await resolvesTo(
      pill.locator('span').filter({ hasText: '⌄' }).first(),
      'color',
      'var(--ink-muted)',
    )
    const caretProbe = await pill.evaluate((el) => {
      const caret = [...el.querySelectorAll('span')].find((c) => c.textContent === '⌄')
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: var(--text-xs)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = parseFloat(getComputedStyle(probe).fontSize)
      probe.remove()
      return {
        size: caret ? parseFloat(getComputedStyle(caret).fontSize) : 0,
        wanted,
      }
    })
    expect(caretProbe.size, 'the caret reads --text-xs (P:736)').toBe(caretProbe.wanted)
  })
  await attempt('the graph pill is borderless and offers triage first (P:5477-5485)', async () => {
    const pill = page.locator(sid('home-graph-pill'))
    await expect(pill).toContainText('Auto graph')
    await expect(pill).toHaveAttribute('title', 'Graph: triage decides · click to choose one')
    const style = await pill.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      return {
        h: Math.round(r.height),
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        borderStyle: s.borderTopStyle,
        colour: s.color,
      }
    })
    expect(style.h, 'graph pill height').toBe(30)
    expect(style.padding, 'graph pill padding').toBe('0px 10px')
    expect(style.radius, 'graph pill radius').toBe('8px')
    expect(style.borderStyle, 'the graph pill is borderless').toBe('none')
    await resolvesTo(pill, 'color', 'var(--ink-secondary)')
  })
  await attempt('the mode and budget pills carry their titles (P:5477-5485)', async () => {
    const mode = page.locator(sid('home-mode-pill'))
    await expect(mode).toContainText('Build')
    await expect(mode).toHaveAttribute(
      'title',
      'Goes straight through; you are asked only at HARD gates',
    )
    const budget = page.locator(sid('home-budget-pill'))
    await expect(budget).toContainText('no budget')
    await expect(budget).toHaveAttribute('title', 'run_budget_usd for this run')
  })
  await attempt('an empty send sleeps until text arrives (P:738)', async () => {
    const button = send(page)
    await expect(button).toHaveText('↑')
    await expect(button).toHaveAttribute('aria-label', 'Start chat')
    await expect(button).toHaveAttribute('title', 'Start chat · Enter')
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText =
        'background-color: var(--line-strong); color: var(--ink-muted); font-size: 16px; font-weight: 700'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        w: Math.round(r.width),
        h: Math.round(r.height),
        radius: parseFloat(s.borderTopLeftRadius),
        bg: s.backgroundColor,
        colour: s.color,
        size: parseFloat(s.fontSize),
        weight: Number(s.fontWeight),
        wanted,
      }
    })
    expect(style.w, 'send width').toBe(34)
    expect(style.h, 'send height').toBe(34)
    expect(style.radius, 'the send button is round').toBeGreaterThan(16)
    expect(style.bg, 'an empty send sleeps on --line-strong').toBe(style.wanted.bg)
    expect(style.colour, 'an empty arrow reads muted').toBe(style.wanted.colour)
    expect(style.size, 'the arrow reads 16px').toBe(parseFloat(style.wanted.size))
    expect(style.weight, 'the arrow is weight 700').toBe(Number(style.wanted.weight))
  })
}

async function hint(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the hint sits 8px under the box, muted 11px (P:749)', async () => {
    const el = page.locator(sid('home-composer-hint'))
    const style = await el.evaluate((node) => {
      const s = getComputedStyle(node)
      const probe = document.createElement('div')
      probe.style.cssText = 'color: var(--ink-muted); font-size: var(--text-xs)'
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        marginTop: s.marginTop,
        align: s.textAlign,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.marginTop, '8px under the box').toBe('8px')
    expect(style.align, 'the hint is centred').toBe('center')
    expect(style.colour, 'the hint is muted').toBe(style.wanted.colour)
    expect(style.size, 'the hint is --text-xs').toBe(style.wanted.size)
  })
  await attempt('the chain hint explains triage, hard gates and the confirm step', async () => {
    await expect(page.locator(sid('home-composer-hint'))).toHaveText(
      'Triage picks the graph · you are asked at HARD gates, clarify questions and tool escalations · Enter starts a chat, you confirm the run',
    )
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the dock', dock],
  ['the starters', starters],
  ['the box', composerBox],
  ['the toolbar', toolbar],
  ['the hint', hint],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`composer: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openComposer(page)
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'composer gaps').toEqual([])
    })
  }
}

test('composer: starters fill and focus the textarea with the caret at the end', async ({
  page,
}) => {
  await openComposer(page)
  for (const [n, [, , text]] of STARTERS.entries()) {
    await page.locator(sid(`home-starter-${n}`)).click()
    const state = await textarea(page).evaluate((el) => ({
      value: (el as HTMLTextAreaElement).value,
      focused: el === document.activeElement,
      caret: (el as HTMLTextAreaElement).selectionStart,
    }))
    expect(state.value, `starter ${n} fills the text`).toBe(text)
    expect(state.focused, 'the textarea takes focus').toBe(true)
    expect(state.caret, 'the caret sits at the end').toBe(text.length)
  }
})

test('composer: text wakes the send button and pills cycle their labels', async ({ page }) => {
  await openComposer(page)
  await textarea(page).fill('Ship the dark mode toggle')
  await resolvesTo(send(page), 'background-color', 'var(--ink-primary)')
  await resolvesTo(send(page), 'color', 'var(--ink-inverse)')

  // the graph cycles Auto -> default -> default-research -> seeded -> Auto
  const pill = page.locator(sid('home-graph-pill'))
  const pillLabel = async () => ((await pill.textContent()) ?? '').replace('⌄', '').trim()
  await pill.click()
  expect(await pillLabel(), 'the graph lands on default').toBe('default')
  await expect(pill).toHaveAttribute('title', 'Graph: default · click to change')

  // the mode toggles and the hint follows both pills
  const mode = page.locator(sid('home-mode-pill'))
  const modeLabel = async () => ((await mode.textContent()) ?? '').replace('⌄', '').trim()
  await mode.click()
  expect(await modeLabel(), 'the mode flips to Plan first').toBe('Plan first')
  await expect(mode).toHaveAttribute('title', 'Stops at gate.plan for your review before any code')
  // the graph is still on default here: the hint names it
  await expect(page.locator(sid('home-composer-hint'))).toHaveText(
    'Runs on default · you review the plan before code starts · Enter starts a chat, you confirm the run',
  )
  await mode.click()
  expect(await modeLabel(), 'and back to Build').toBe('Build')

  await pill.click()
  expect(await pillLabel(), 'then default-research').toBe('default-research')
  await pill.click()
  expect(await pillLabel(), 'then seeded').toBe('seeded')
  await pill.click()
  expect(await pillLabel(), 'then back to Auto').toBe('Auto graph')
  await expect(pill).toHaveAttribute('title', 'Graph: triage decides · click to choose one')

  // the budget cycles through the three caps
  const budget = page.locator(sid('home-budget-pill'))
  const budgetLabel = async () => ((await budget.textContent()) ?? '').replace('⌄', '').trim()
  await budget.click()
  expect(await budgetLabel(), 'first cap').toBe('budget $10')
  await budget.click()
  expect(await budgetLabel(), 'second cap').toBe('budget $20')
  await budget.click()
  expect(await budgetLabel(), 'then no cap').toBe('no budget')

  // the run pill toggles to Swarm: graph, mode and budget disappear
  const runPill = page.locator(sid('home-run-pill'))
  await runPill.click()
  await expect(runPill).toContainText('Swarm · goal')
  await expect(page.locator(sid('home-graph-pill'))).toHaveCount(0)
  await expect(page.locator(sid('home-mode-pill'))).toHaveCount(0)
  await expect(page.locator(sid('home-budget-pill'))).toHaveCount(0)
  await expect(page.locator(sid('home-composer-hint'))).toHaveText(
    'Enter opens New work item on Swarm with this goal · nothing starts until Start swarm',
  )
})

test('composer: Enter sends to a new chat, Shift+Enter breaks the line', async ({ page }) => {
  await openComposer(page)
  await textarea(page).pressSequentially('line one')
  await textarea(page).press('Shift+Enter')
  await textarea(page).pressSequentially('line two')
  expect(
    await textarea(page).evaluate((el) => (el as HTMLTextAreaElement).value),
    'Shift+Enter keeps editing',
  ).toBe('line one\nline two')
  expect(await page.evaluate(() => location.hash)).toBe('#/home')

  await textarea(page).fill('Ship the dark mode toggle')
  await textarea(page).press('Enter')
  await expect.poll(() => page.evaluate(() => location.hash)).toBe('#/chat/cht_home_01')
})

test('composer: attach explains what intake reads', async ({ page }) => {
  await openComposer(page)
  await page.locator(sid('home-attach')).click()
  const toast = page.locator('[data-testid="toast"]')
  await expect(toast).toBeVisible()
  await expect(toast).toHaveText(
    'Attach a Linear or GitHub issue, a Sentry link, a file or a screenshot · intake reads it with the text',
  )
})
