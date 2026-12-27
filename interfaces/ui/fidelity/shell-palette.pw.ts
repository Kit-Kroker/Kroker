import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, expectBox, expectType, openScreen } from './harness'
import { palette } from './fixtures'

// T1404: the v14 command palette (v14 §1.2; the overlay spans P:2247-2261,
// the Mod+K toggle P:4079, the palette key handling P:5580-5581; FR-SH-005).
// Opened on the dashboard with Control+k. Geometry cites P; colours are
// asserted in BOTH themes against the resolved token, never a literal.
// Failures collect per section instead of short-circuiting.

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

async function openPalette(page: Page): Promise<void> {
  await page.keyboard.press('Control+k')
  await page.locator(sid('palette-backdrop')).waitFor({ state: 'visible' })
}

const backdrop = (page: Page) => page.locator(sid('palette-backdrop'))
const card = (page: Page) => page.locator(`${sid('palette-backdrop')} > div`)
const list = (page: Page) => page.locator(`${sid('palette-backdrop')} [role="listbox"]`)
const commands = (page: Page) =>
  page.locator(`${sid('palette-backdrop')} ${sid('palette-command')}`)

async function chrome(page: Page, attempt: Attempt): Promise<void> {
  // clause: COMMAND_PALETTE-6
  // P:2247-2248 — the backdrop pads 150px from the top and holds a 620px
  // card at radius-14 on --ground-raised behind 1px --line and the overlay
  // shadow.
  await openPalette(page)
  await attempt('backdrop ground and top space (P:2247)', async () => {
    await resolvesTo(backdrop(page), 'background-color', 'var(--backdrop)')
    const padding = await backdrop(page).evaluate((el) => getComputedStyle(el).paddingTop)
    expect(padding, 'backdrop padding top').toBe('150px')
  })
  await attempt('card box (P:2248)', async () => {
    await expectBox(card(page), { width: 620, y: 150 })
  })
  await attempt('card chrome (P:2248)', async () => {
    await resolvesTo(card(page), 'border-radius', 'var(--radius-14)')
    await resolvesTo(card(page), 'background-color', 'var(--ground-raised)')
    await resolvesTo(card(page), 'border-top-color', 'var(--line)')
    await resolvesTo(card(page), 'box-shadow', 'var(--shadow-overlay)')
    const width = await card(page).evaluate((el) => getComputedStyle(el).borderTopWidth)
    expect(width, 'card border width').toBe('1px')
  })
}

async function searchInput(page: Page, attempt: Attempt): Promise<void> {
  // clause: COMMAND_PALETTE-7
  // P:2249 — 18px 20px padding, 16px sans in --ink-primary above a 1px
  // --line bottom border; the placeholder names the search.
  await openPalette(page)
  const input = page.locator(sid('palette-input'))
  await attempt('placeholder and accessible name (P:2249)', async () => {
    await expect(input).toHaveAttribute('placeholder', 'Search commands…')
    await expect(input).toHaveAttribute('aria-label', 'Search commands')
  })
  await attempt('input type (P:2249)', async () => {
    await expectType(input, { size: 16, family: 'sans' })
    await resolvesTo(input, 'color', 'var(--ink-primary)')
    await resolvesTo(input, 'border-bottom-color', 'var(--line)')
    const style = await input.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        top: s.paddingTop,
        right: s.paddingRight,
        bottom: s.paddingBottom,
        left: s.paddingLeft,
        border: s.borderBottomWidth,
      }
    })
    expect(style.top, 'input padding top').toBe('18px')
    expect(style.right, 'input padding right').toBe('20px')
    expect(style.bottom, 'input padding bottom').toBe('18px')
    expect(style.left, 'input padding left').toBe('20px')
    expect(style.border, 'input bottom border width').toBe('1px')
  })
}

async function commandList(page: Page, attempt: Attempt): Promise<void> {
  // clause: COMMAND_PALETTE-8
  // P:2250-2251 — a 420px scroll window with 6px padding; rows pad 10px
  // 14px at radius-md with a 12px gap and 14px sans type, the hint at 12px
  // in --ink-muted; the highlighted row sits on --ground-canvas.
  await openPalette(page)
  await attempt('list window (P:2250)', async () => {
    const style = await list(page).evaluate((el) => {
      const s = getComputedStyle(el)
      return { maxHeight: s.maxHeight, padding: s.padding }
    })
    expect(style.maxHeight, 'list max height').toBe('420px')
    expect(style.padding, 'list padding').toBe('6px')
  })
  const row = commands(page).first()
  await attempt('row metrics (P:2251)', async () => {
    const style = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        top: s.paddingTop,
        right: s.paddingRight,
        bottom: s.paddingBottom,
        left: s.paddingLeft,
        gap: s.gap,
      }
    })
    expect(style.top, 'row padding top').toBe('10px')
    expect(style.right, 'row padding right').toBe('14px')
    expect(style.bottom, 'row padding bottom').toBe('10px')
    expect(style.left, 'row padding left').toBe('14px')
    expect(style.gap, 'row gap').toBe('12px')
    await expectType(row, { size: 14, family: 'sans' })
    await resolvesTo(row, 'border-radius', 'var(--radius-md)')
  })
  await attempt('hint type (P:2251)', async () => {
    const hint = row.locator('.cmd-hint')
    await expectType(hint, { size: 12 })
    await resolvesTo(hint, 'color', 'var(--ink-muted)')
  })
  await attempt('the highlighted row sits on the canvas ground (P:2251)', async () => {
    await resolvesTo(commands(page).first(), 'background-color', 'var(--ground-canvas)')
    const idle = await commands(page)
      .nth(1)
      .evaluate((el) => getComputedStyle(el).backgroundColor)
    expect(
      idle === 'transparent' || idle === 'rgba(0, 0, 0, 0)',
      'the idle row is unhighlighted',
    ).toBe(true)
  })
  await attempt('pointing a row moves the highlight (P:2251)', async () => {
    await commands(page).nth(1).hover()
    await expect(commands(page).nth(1)).toHaveAttribute('aria-selected', 'true')
    await expect(commands(page).first()).toHaveAttribute('aria-selected', 'false')
    await resolvesTo(commands(page).nth(1), 'background-color', 'var(--ground-canvas)')
  })
}

async function shortcutHint(page: Page, attempt: Attempt): Promise<void> {
  // clause: COMMAND_PALETTE-9
  // the console shows this platform's single key beside the input (FR-X-013),
  // 12px in --ink-muted; mirrors shared/shortcuts.ts' detection.
  await openPalette(page)
  const hint = page.locator(`${sid('palette-backdrop')} .shortcut-hint`)
  const expected = await page.evaluate(() => {
    const nav = navigator as Navigator & { userAgentData?: { platform?: string } }
    const platform = nav.userAgentData?.platform ?? nav.platform ?? nav.userAgent ?? ''
    return /mac|iphone|ipad|ipod/i.test(platform) ? '⌘K' : 'Ctrl+K'
  })
  await attempt(`the console shows the shortcut hint (${expected})`, async () => {
    await expect(hint).toHaveText(expected)
  })
  await attempt('hint type', async () => {
    await expectType(hint, { size: 12 })
    await resolvesTo(hint, 'color', 'var(--ink-muted)')
  })
  await attempt('the hint sits beside the input', async () => {
    const [inputBox, hintBox] = [await box(page.locator(sid('palette-input'))), await box(hint)]
    const sameRow =
      hintBox.y < inputBox.y + inputBox.height && hintBox.y + hintBox.height > inputBox.y
    expect(sameRow, 'the hint shares the input row').toBe(true)
    expect(hintBox.x, 'the hint sits to the right of the input text').toBeGreaterThan(inputBox.x)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the backdrop and card', chrome],
  ['the search input', searchInput],
  ['the command list', commandList],
  ['the shortcut hint', shortcutHint],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`palette: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openScreen(page, '/', { app: 'dashboard', theme, scenario: palette })
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'palette gaps').toEqual([])
    })
  }
}

test('palette: opening focuses the input and closing gives the focus back', async ({ page }) => {
  // clause: COMMAND_PALETTE-10
  await openScreen(page, '/', { app: 'dashboard', scenario: palette })
  const newChat = page.locator(sid('new-chat'))
  await newChat.focus()
  await openPalette(page)
  const input = page.locator(sid('palette-input'))
  expect(
    await input.evaluate((el) => el === document.activeElement),
    'the input takes focus (P:4079)',
  ).toBe(true)
  await page.keyboard.press('Escape')
  await expect(backdrop(page)).toHaveCount(0)
  expect(
    await newChat.evaluate((el) => el === document.activeElement),
    'focus returns to the previously focused element',
  ).toBe(true)
})

test('palette: the console lists the run board, settings entries and designs', async ({ page }) => {
  await openScreen(page, '/', { app: 'dashboard', scenario: palette })
  await openPalette(page)
  const rows = (label: string) => commands(page).filter({ hasText: label })
  // the run board hints the shell's running chain run
  await expect(rows('Open run board')).toHaveCount(1)
  await expect(rows('Open run board')).toContainText('run_board')
  await expect(rows('Integrations')).toHaveCount(1)
  await expect(rows('Integrations')).toContainText('company')
  await expect(rows('Models')).toHaveCount(1)
  await expect(rows('Models')).toContainText('providers · routing')
  await expect(rows('Design Intake Triage')).toHaveCount(1)
  await expect(rows('Design Docs Rollout')).toHaveCount(1)
  // the live swarm stays listed — and it is the only swarm row: the chain
  // run never poses as a swarm (the mock serves one static /runs body, so
  // this fixture keeps the chain run out of the swarm reader's page)
  await expect(rows('Open swarm swm_live')).toHaveCount(1)
  await expect(commands(page).filter({ hasText: 'Open swarm' })).toHaveCount(1)
})

test('palette: arrowing to the last command keeps it scrolled into view', async ({ page }) => {
  // clause: COMMAND_PALETTE-11
  await openScreen(page, '/', { app: 'dashboard', scenario: palette })
  await openPalette(page)
  const rows = commands(page)
  const total = await rows.count()
  expect(total, 'the fixture fills more rows than the window shows (P:2250)').toBeGreaterThan(12)
  for (let i = 1; i < total; i++) await page.keyboard.press('ArrowDown')
  await expect(rows.last()).toHaveAttribute('aria-selected', 'true')
  const [lastRow, window] = [await box(rows.last()), await box(list(page))]
  expect(
    lastRow.y,
    'the highlighted last row enters the list window (P:5580-5581)',
  ).toBeGreaterThanOrEqual(window.y - 1)
  expect(
    lastRow.y + lastRow.height,
    'the highlighted last row stays inside it',
  ).toBeLessThanOrEqual(window.y + window.height + 1)
})
