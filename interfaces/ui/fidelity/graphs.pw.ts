import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { graphs } from './fixtures'

// T1901: the graphs screen (V:graphs; v14 §5.4; FR-FAC-021, FR-FAC-010,
// FR-X-018; P:2108-2176, 2494-2524). Opened on the dashboard at /#/graphs
// with the graphs fixture. The main column, the cards, the definition
// history grid, the PipelineConfig aside and the New graph modal are
// measured here; colours via tokens only.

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

async function openGraphs(page: Page, width = 1920, height = 1080): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/graphs', {
    app: 'dashboard',
    scenario: graphs.ok,
    width,
    height,
  })
  await page.locator(sid('graphs-view')).waitFor({ state: 'visible' })
  await page.locator('[data-testid="catalog-name"]').first().waitFor({ state: 'visible' })
}

async function mainSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the main column pads 28px 36px 40px under a 24px heading (P:2109-2112)',
    async () => {
      const view = page.locator(sid('graphs-view'))
      const padding = await view.evaluate((el) => getComputedStyle(el).padding)
      expect(padding, 'the main column pads 28px 36px 40px').toBe('28px 36px 40px')
      const head = view.locator('h1')
      await expect(head).toHaveText('Graphs')
      await expectType(head, { size: 24, weight: 600 })
      await expect(view).toContainText(
        'Shipped graphs. Each saved version is stored by content_sha; layout is excluded.',
      )
    },
  )
  await attempt('the cards fill three equal columns 14px apart (P:2113)', async () => {
    const grid = page.locator(`${sid('new-graph-card')}`).locator('xpath=..')
    const style = await grid.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.gap }
    })
    const widths = style.columns.split(' ').map(parseFloat)
    expect(widths, 'three columns').toHaveLength(3)
    for (const width of widths) expect(width, 'equal columns').toBeCloseTo(widths[0], 0)
    expect(style.gap, '14px between the cards').toBe('14px')
  })
  await attempt('a card pads 18px 20px at radius lg on the shell ground (P:2115)', async () => {
    const shell = page
      .locator(`${sid('graphs-view')} [data-testid="catalog-kicker"]`)
      .locator('xpath=ancestor::*[contains(@class, "cmp-catalog-card")]')
      .first()
    const style = await shell.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(style.padding, 'a card pads 18px 20px').toBe('18px 20px')
    await expectToken(shell, 'border-top-left-radius', '--radius-lg')
    await expectToken(shell, 'background-color', '--ground-shell')
    await expectToken(shell, 'border-top-color', '--line')
    const name = page.locator(`${sid('graphs-view')} [data-testid="catalog-name"]`).first()
    await expect(name).toHaveText('standard')
    await expectToken(name, 'font-size', '--text-xl')
    await expectType(name, { weight: 600, family: 'mono' })
  })
  await attempt('the New graph card is a 200px dashed invitation (P:2130-2140)', async () => {
    const card = page.locator(sid('new-graph-card'))
    const style = await card.evaluate((el) => {
      const s = getComputedStyle(el)
      return { min: s.minHeight, dash: s.borderTopStyle }
    })
    expect(parseFloat(style.min), 'the card invites from 200px').toBeGreaterThanOrEqual(200)
    expect(style.dash, 'the border is dashed').toBe('dashed')
    await expectToken(card, 'border-top-color', '--line-strong')
    await expect(card).toContainText('New graph')
    await expect(card).toContainText('Start blank or copy an existing graph')
  })
}

async function historySweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the history is a grid with the seven contract columns (P:2145-2148)', async () => {
    const grid = page.locator(sid('definition-history'))
    await expect(grid).toContainText('content_sha')
    await expect(grid).toContainText('What changed')
    await expect(grid).toContainText('Completed')
    const style = await grid.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.columnGap }
    })
    const widths = style.columns.split(' ').map(parseFloat)
    expect(widths, 'seven tracks').toHaveLength(7)
    expect(widths.slice(0, 2), 'sha and graph lead').toEqual([120, 150])
    expect(widths[4], 'runs is narrow').toBe(70)
    expect(widths[6], 'the action column closes the row').toBe(110)
    await expectToken(grid, 'column-gap', '--space-3')
  })
  await attempt('a row pads 11px 16px at radius 9 on the shell ground (P:2150)', async () => {
    const row = page.locator(sid('history-row')).first()
    const style = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(style.padding, 'a row pads 11px 16px').toBe('11px 16px')
    await expectToken(row, 'border-top-left-radius', '--radius-9')
    await expectToken(row, 'background-color', '--ground-shell')
  })
  await attempt(
    'the live row carries its border; the others offer Make live (P:2158-2166)',
    async () => {
      const rows = page.locator(sid('history-row'))
      await expect(rows).toHaveCount(3)
      const live = page.locator(`${sid('history-row')}[data-live="true"]`)
      await expect(live).toHaveCount(1)
      await expect(live.locator(sid('history-live'))).toHaveText('● live')
      await expectToken(live, 'border-top-color', '--line-strong')
      const others = page.locator(`${sid('history-row')}[data-live="false"]`)
      await expect(others).toHaveCount(2)
      await expectToken(others.first(), 'border-top-color', '--line')
      await expect(others.first().locator(sid('history-make-live'))).toHaveText('Make live')
      await expect(rows.nth(0).locator(sid('history-sha'))).toHaveText('9f21…7c0b')
      await expect(rows.nth(0).locator(sid('history-graph'))).toHaveText('standard')
      await expect(rows.nth(0).locator(sid('history-what'))).toContainText('not recorded')
      await expect(rows.nth(0).locator(sid('history-by'))).toHaveText('Dana')
      await expect(rows.nth(0).locator(sid('history-runs'))).toHaveText('128')
      const completed = rows.nth(0).locator(sid('history-completed'))
      await expect(completed).toContainText('92.5%')
      const hasBar = await completed.evaluate((el) => el.firstElementChild !== null)
      expect(hasBar, 'the completed cell carries its bar').toBe(true)
      // the version without usage reads an em dash
      await expect(rows.nth(1).locator(sid('history-runs'))).toHaveText('—')
      await expect(rows.nth(1).locator(sid('history-completed'))).toHaveText('—')
    },
  )
}

async function asideSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the config aside is a 460px shell panel with a left line (P:2169-2173)',
    async () => {
      const aside = page.locator(sid('config-panel'))
      const frame = await box(aside)
      expect(frame.width, 'the aside is 460px wide').toBe(460)
      const style = await aside.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, left: s.borderLeftWidth }
      })
      expect(style.padding, 'the aside pads 28px 24px 40px').toBe('28px 24px 40px')
      expect(style.left, 'the aside keeps a left line').toBe('1px')
      await expectToken(aside, 'background-color', '--ground-shell')
      await expectToken(aside, 'border-left-color', '--line')
      await expect(aside).toContainText('PipelineConfig')
      await expect(aside).toContainText(
        'Roles, gates and limits a run reads. Not part of the graph’s content_sha.',
      )
    },
  )
  await attempt(
    'the config checks and sections read pass, fail and not measured (P:2174-2176)',
    async () => {
      const checks = page.locator(sid('config-check'))
      await expect(checks).toHaveCount(2)
      await expect(checks.nth(0)).toHaveAttribute('data-state', 'pass')
      await expect(checks.nth(0)).toContainText('✓')
      await expect(checks.nth(0)).toContainText('pass')
      await expect(checks.nth(1)).toHaveAttribute('data-state', 'fail')
      await expect(checks.nth(1)).toContainText('✕')
      await expect(checks.nth(1)).toContainText('fail')
      const section = page.locator(sid('config-section'))
      await expect(section).toContainText('Coverage')
      const rows = page.locator(sid('config-row'))
      await expect(rows.first()).toContainText('steps_covered')
      await expect(rows.first()).toContainText('24')
      await expect(rows.nth(1)).toContainText('not measured')
    },
  )
}

async function modalSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the modal opens 620 wide with the name field and the start options (P:2494-2524)',
    async () => {
      await page.locator(sid('new-graph-card')).click()
      const dialog = page.locator(sid('new-graph-modal'))
      await expect(dialog).toBeVisible()
      const frame = await box(dialog)
      expect(frame.width, 'the modal is 620 wide').toBe(620)
      await expect(dialog.locator(sid('new-graph-name'))).toBeVisible()
      await expect(dialog.locator(sid('new-graph-note'))).toHaveText(
        'The name the pipeline picker shows.',
      )
      const options = dialog.locator(sid('new-graph-from'))
      await expect(options).toHaveCount(2) // Blank + the fixture's one pipeline
      await expect(options.nth(0)).toHaveAttribute('data-key', 'blank')
      await expect(options.nth(0)).toHaveAttribute('aria-pressed', 'true')
      await expect(options.nth(1)).toHaveAttribute('data-key', 'def_standard')
      await expect(options.nth(1)).toHaveAttribute('aria-pressed', 'false')
      await expect(options.nth(1)).toContainText('copy · 7 steps')
      await expect(dialog).toContainText(
        'Opens in Factory as a draft. Runs can use it after Publish.',
      )
      await expect(dialog.locator(sid('new-graph-create'))).toBeDisabled()
    },
  )
  await attempt('a good name enables create; cancel closes', async () => {
    const dialog = page.locator(sid('new-graph-modal'))
    if ((await dialog.count()) === 0) await page.locator(sid('new-graph-card')).click()
    await dialog.locator(sid('new-graph-name')).fill('hotfix')
    await expect(dialog.locator(sid('new-graph-create'))).toBeEnabled()
    await dialog.locator(sid('new-graph-cancel')).click()
    await expect(page.locator(sid('new-graph-modal'))).toHaveCount(0)
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the page holds at 1280 with the aside; the history scrolls inside itself (NFR-P7-13)',
    async () => {
      const frame = await box(page.locator(sid('config-panel')))
      expect(frame.width, 'the aside stays 460px').toBe(460)
      await expect(page.locator(sid('history-row')).first()).toBeVisible()
      const doc = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }))
      expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    },
  )
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the main column', mainSweep],
  ['the history', historySweep],
  ['the config aside', asideSweep],
  ['the new-graph modal', modalSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`graphs: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openGraphs(page, 1280, 800)
      else await openGraphs(page)
      await sweep(page, attempt)
      expect(problems, 'graphs gaps').toEqual([])
    })
  }
}
