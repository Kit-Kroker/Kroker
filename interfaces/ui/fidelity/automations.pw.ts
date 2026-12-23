import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { automationsOk } from './fixtures'

// T1904: the automations screen (V:automations; v14 §11; FR-AUT-004..007;
// FR-X-018; P:1977-2021). The header with its disabled builder, the
// template cards, the Yours table and the From Kroker cards are measured
// here; the theme rides openScreen. Colours via tokens only.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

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

async function openAutomations(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/automations', {
    app: 'dashboard',
    scenario: automationsOk.ok,
    theme,
    width,
    height,
  })
  await page.locator('[data-testid^="automation-row-"]').first().waitFor({ state: 'visible' })
}

async function mainSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the view pads 28px 36px 48px; the block caps at 1180px, 26px apart (P:1978-1979)',
    async () => {
      const view = page.locator(sid('automations-view'))
      const padding = await view.evaluate((el) => getComputedStyle(el).padding)
      expect(padding, 'the view pads 28px 36px 48px').toBe('28px 36px 48px')
      const block = view.locator('> div').first()
      const blockStyle = await block.evaluate((el) => {
        const s = getComputedStyle(el)
        return { width: s.maxWidth, gap: s.rowGap, column: s.columnGap }
      })
      expect(blockStyle.width, 'the inner block caps at 1180px').toBe('1180px')
      expect(
        blockStyle.gap === 'normal' ? blockStyle.column : blockStyle.gap,
        '26px between the sections',
      ).toBe('26px')
      const head = view.locator('h1')
      await expect(head).toHaveText('Automations')
      await expectType(head, { size: 24, weight: 600 })
      const lede = view.locator(sid('automations-lede'))
      await expect(lede).toContainText('Agents that start on their own')
      await expectToken(lede, 'font-size', '--text-13-5')
    },
  )
  await attempt(
    'the builder button reads disabled with its radius and weight (P:1982)',
    async () => {
      const fresh = page.locator(sid('new-automation'))
      await expect(fresh).toBeDisabled()
      const radius = await fresh.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
      if (radius !== '8px') {
        await expectToken(fresh, 'border-top-left-radius', '--radius-md')
      } else {
        expect(radius, 'the builder rounds at 8px').toBe('8px')
      }
      await expectToken(fresh, 'font-size', '--text-md')
      await expectType(fresh, { weight: 600 })
    },
  )
}

async function templatesSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('four template cards in a 4-track grid 10px apart (P:1985-1989)', async () => {
    const section = page.locator(sid('automation-templates'))
    await expect(section).toContainText('Start from a template')
    const cards = section.locator('[data-testid^="tpl-"]')
    await expect(cards).toHaveCount(4)
    const grid = cards.first().locator('xpath=..')
    const style = await grid.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.columnGap }
    })
    const widths = style.columns.split(' ').map(parseFloat)
    expect(widths, 'four equal tracks').toHaveLength(4)
    for (const width of widths) expect(width, 'equal tracks').toBeCloseTo(widths[0], 0)
    expect(style.gap, '10px between the cards').toBe('10px')
    const card = cards.first()
    const cardStyle = await card.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius, column: s.columnGap }
    })
    expect(cardStyle.padding, 'a card pads 12px 14px').toBe('12px 14px')
    await expectToken(card, 'border-top-left-radius', '--radius-10')
    await expectToken(card, 'border-top-color', '--line')
    await expectToken(card, 'background-color', '--ground-shell')
    const name = card.locator('span').first()
    await expectToken(name, 'font-size', '--text-md')
    await expectType(name, { weight: 600 })
    const trigger = card.locator('span').nth(1)
    await expectToken(trigger, 'font-size', '--text-xs')
  })
}

async function tableSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the table rounds at 10 over a shell head row (P:1993-1996)', async () => {
    const table = page.locator(sid('automations-yours')).locator('> div').first()
    await expectToken(table, 'border-top-color', '--line')
    await expectToken(table, 'border-top-left-radius', '--radius-10')
    const head = page.locator(sid('automations-yours-head'))
    const headStyle = await head.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, ground: s.backgroundColor }
    })
    expect(headStyle.padding, 'the head row pads 8px 16px').toBe('8px 16px')
    await expectToken(head, 'background-color', '--ground-shell')
    await expectToken(head, 'font-size', '--text-xs')
    const headGrid = await gridOf(head)
    expect(headGrid.columns.split(' ').map(parseFloat)).toHaveLength(6)
  })
  await attempt(
    'head and rows share the 52px grid, the arms 1.4 : 1 (P:1994, P:2000)',
    async () => {
      const row = page.locator('[data-testid^="automation-row-"]').first()
      const style = await gridOf(row)
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'six tracks').toHaveLength(6)
      expect(widths[0], 'the switch track is 52px').toBe(52)
      expect(widths[2] / widths[1], 'the name leads at 1.4 parts').toBeCloseTo(1 / 1.4, 1)
      expect(widths[3], 'the runs-as track is 130px').toBe(130)
      expect(widths[4], 'the last-run track is 140px').toBe(140)
      expect(widths[5], 'the action track is 80px').toBe(80)
      const rowStyle = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, gap: s.columnGap }
      })
      expect(rowStyle.padding, 'a row pads 10px 16px').toBe('10px 16px')
      expect(rowStyle.gap, '12px between the cells').toBe('12px')
      await expectToken(row, 'border-top-color', '--line')
    },
  )
  await attempt(
    'the switch is a 34x20 track with a 14px knob; Run now is a 4px 9px chip (P:1998-2001)',
    async () => {
      const on = page.locator('[data-testid^="automation-row-"]').first()
      const toggle = on.locator('[data-testid^="toggle-"]')
      const track = toggle.locator('span').first()
      const trackBox = await box(track)
      expect(trackBox.width, 'the switch track is 34px wide').toBe(34)
      expect(trackBox.height, 'the switch track is 20px tall').toBe(20)
      const knob = track.locator('span').first()
      const knobBox = await box(knob)
      expect(knobBox.width, 'the knob is 14px wide').toBe(14)
      expect(knobBox.height, 'the knob is 14px tall').toBe(14)
      const runnow = on.locator('[data-testid^="runnow-"]')
      const runnowStyle = await runnow.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, size: s.fontSize }
      })
      expect(runnowStyle.padding, 'Run now pads 4px 9px').toBe('4px 9px')
      await expectToken(runnow, 'border-top-color', '--line-strong')
      await expectToken(runnow, 'font-size', '--text-xs')
      // the switched-off row dims to 0.6
      const off = page.locator('[data-testid^="automation-row-"].is-off').first()
      const opacity = await off.evaluate((el) => getComputedStyle(el).opacity)
      expect(parseFloat(opacity), 'the off row dims to 0.6').toBeCloseTo(0.6, 1)
    },
  )
}

async function krokerSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the From Kroker cards sit in three equal tracks (P:2005-2013)', async () => {
    const section = page.locator(sid('automations-from-kroker'))
    await expect(section).toContainText('From Kroker')
    const cards = section.locator('[data-testid^="kroker-card-"]')
    await expect(cards).toHaveCount(3)
    const grid = cards.first().locator('xpath=..')
    const style = await grid.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.columnGap }
    })
    const widths = style.columns.split(' ').map(parseFloat)
    expect(widths, 'three equal tracks').toHaveLength(3)
    for (const width of widths) expect(width, 'equal tracks').toBeCloseTo(widths[0], 0)
    expect(style.gap, '12px between the cards').toBe('12px')
    const card = cards.first()
    const cardStyle = await card.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(cardStyle.padding, 'a card pads 14px 16px').toBe('14px 16px')
    await expectToken(card, 'border-top-left-radius', '--radius-10')
    await expectToken(card, 'border-top-color', '--line')
    await expectToken(card, 'background-color', '--ground-shell')
    await expect(card).toContainText('activity not measured')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the shadow tag stays on one line beside a truncated name', async () => {
    const tag = page.locator('[data-testid^="mode-"]').first()
    const { height, line } = await tag.evaluate((el) => ({
      height: el.getBoundingClientRect().height,
      line: parseFloat(getComputedStyle(el).fontSize) * 2,
    }))
    expect(height, 'one line of text').toBeLessThan(line)
  })
  await attempt('the screen holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator('[data-testid^="automation-row-"]').first()).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

/** The grid a locator's element lays its children out in, read back in px. */
function gridOf(locator: ReturnType<Page['locator']>) {
  return locator.evaluate((el) => ({ columns: getComputedStyle(el).gridTemplateColumns }))
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the main column', mainSweep],
  ['the templates', templatesSweep],
  ['the yours table', tableSweep],
  ['the from-kroker cards', krokerSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`automations: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openAutomations(page, theme, 1280, 800)
      else await openAutomations(page, theme)
      await sweep(page, attempt)
      expect(problems, 'automations gaps').toEqual([])
    })
  }
}
