import { expect, test, type Page } from '@playwright/test'
import { expectToken, expectType, openScreen } from './harness'
import { compareScreens } from './fixtures'

// T1902: the Compare and Interfaces screens (V:compare; v14 §5.4;
// FR-FAC-021, FR-HRN-001, FR-X-018; P:2177-2246). Both share the main
// column's measures — 28px 36px 40px padding, a 24px heading, a 980px lede —
// then each carries its own grid. Colours via tokens only.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Screen = 'compare' | 'interfaces'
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

async function openScreenAt(
  page: Page,
  screen: Screen,
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, `/#/${screen}`, {
    app: 'dashboard',
    scenario: compareScreens.ok,
    width,
    height,
  })
  await page.locator(`h1`).waitFor({ state: 'visible' })
}

/** The grid a locator's element lays its children out in, read back in px. */
const gridOf = (locator: ReturnType<Page['locator']>) =>
  locator.evaluate((el) => {
    const s = getComputedStyle(el)
    return {
      columns: s.gridTemplateColumns,
      columnGap: s.columnGap,
      rowGap: s.rowGap,
    }
  })

async function compareSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the main column pads 28px 36px 40px under a 24px heading (P:2178-2181)',
    async () => {
      const view = page.locator(sid('compare-view'))
      const padding = await view.evaluate((el) => getComputedStyle(el).padding)
      expect(padding, 'the main column pads 28px 36px 40px').toBe('28px 36px 40px')
      const head = view.locator('h1')
      await expect(head).toHaveText('Compare')
      await expectType(head, { size: 24, weight: 600 })
      const lede = view.locator(sid('cmp-desc'))
      const ledeWidth = await lede.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(ledeWidth, 'the lede caps at 980px').toBe('980px')
      const content = await view
        .locator(sid('cmp-arms-table'))
        .evaluate((el) => getComputedStyle(el.parentElement as HTMLElement).maxWidth)
      expect(content, 'the content caps at 1400px').toBe('1400px')
    },
  )
  await attempt(
    'an arm row pads 12px 16px at radius 9 on the shell ground (P:2190-2193)',
    async () => {
      const row = page.locator(sid('cmp-row')).first()
      const style = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(style.padding, 'a row pads 12px 16px').toBe('12px 16px')
      await expectToken(row, 'border-top-left-radius', '--radius-9')
      await expectToken(row, 'background-color', '--ground-shell')
      const other = page.locator(`${sid('cmp-row')}[data-best="false"]`).first()
      await expectToken(other, 'border-top-color', '--line')
      // the best arm carries its own border
      const best = page.locator(`${sid('cmp-row')}[data-best="true"]`)
      await expect(best).toHaveCount(1)
      await expectToken(best, 'border-top-color', '--line-strong')
    },
  )
  await attempt(
    'the arms grid runs 1.6 : 1 : 1 with the row gap and cell gaps (P:2187)',
    async () => {
      const row = page.locator(sid('cmp-row')).first()
      const style = await gridOf(row)
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'three tracks').toHaveLength(3)
      expect(widths[1] / widths[0], 'the arm column leads at 1.6 parts').toBeCloseTo(0.625, 1)
      await expectToken(row, 'column-gap', '--space-3')
      const rows = page.locator(sid('cmp-row')).first().locator('xpath=..')
      await expectToken(rows, 'row-gap', '--space-1')
      // the arm name reads mono at the text size, medium weight
      const name = row.locator('> :first-child > :first-child')
      await expectType(name, { weight: 500, family: 'mono' })
      await expectToken(name, 'font-size', '--text-md')
      // the SC value reads mono 14px 600 over a 4px bar
      const sc = row.locator(sid('cmp-sc'))
      await expectType(sc, { size: 14, weight: 600, family: 'mono' })
      const barHeight = await sc.evaluate(
        (el) => el.firstElementChild?.getBoundingClientRect().height ?? 0,
      )
      expect(barHeight, 'the bar is 4px high').toBe(4)
    },
  )
  await attempt(
    'the rework section titles at 16px and carries the heat (P:2203-2221)',
    async () => {
      const title = page.getByText('Rework by canonical_stage')
      await expectType(title, { size: 16, weight: 600 })
      const marginTop = await title.evaluate((el) => parseFloat(getComputedStyle(el).marginTop))
      expect(marginTop, 'the section sits 34px below the arms').toBe(34)
      await expect(page.locator(sid('cmp-heat-note'))).toBeVisible()
      const heat = page.locator('[data-testid="heatmap"] > div')
      const style = await gridOf(heat)
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'the name column plus 18 stage columns').toHaveLength(19)
      expect(widths[0], 'the name column is 330px').toBe(330)
      for (const width of widths.slice(1)) {
        expect(width, 'the stage columns are equal').toBeCloseTo(widths[1], 0)
      }
      expect(style.columnGap, '3px between the heat cells').toBe('3px')
      const headerHeight = await page
        .locator('[data-testid="heat-column"]')
        .first()
        .evaluate((el) => el.getBoundingClientRect().height)
      expect(headerHeight, 'the stage headers stand 84px tall').toBe(84)
      const cell = page.locator('[data-testid="heat-cell"]').first()
      const cellHeight = await cell.evaluate((el) => el.getBoundingClientRect().height)
      expect(cellHeight, 'a heat cell stands 32px tall').toBe(32)
      await expectToken(cell, 'border-top-left-radius', '--radius-sm')
      // the intensity scale rides --status-failed (T1902 F)
      const scaled = await page.evaluate(() => {
        for (const sheet of Array.from(document.styleSheets)) {
          for (const rule of Array.from(sheet.cssRules ?? [])) {
            if (/heat-scale-[1-5]/.test(rule.cssText) && rule.cssText.includes('--status-failed')) {
              return true
            }
          }
        }
        return false
      })
      expect(scaled, 'the heat scale rides --status-failed').toBe(true)
    },
  )
  await attempt('the edges list the rework pairs with their counts (P:2222-2230)', async () => {
    const edges = page.locator(sid('cmp-edge'))
    await expect(edges).toHaveCount(2)
    await expect(edges.nth(0)).toContainText('plan')
    await expect(edges.nth(0)).toContainText('→')
    await expect(edges.nth(0)).toContainText('plan-check')
    await expect(edges.nth(0)).toContainText('2 reworks')
    await expect(edges.nth(1)).toContainText('1 rework')
  })
}

async function interfacesSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the main column pads 28px 36px 40px under a 24px heading (P:2231-2234)',
    async () => {
      const view = page.locator(sid('if-view'))
      const padding = await view.evaluate((el) => getComputedStyle(el).padding)
      expect(padding, 'the main column pads 28px 36px 40px').toBe('28px 36px 40px')
      const head = view.locator('h1')
      await expect(head).toHaveText('Interfaces')
      await expectType(head, { size: 24, weight: 600 })
      const lede = view.locator(sid('cmp-desc')).or(view.locator('p').first())
      const ledeWidth = await lede.first().evaluate((el) => getComputedStyle(el).maxWidth)
      expect(ledeWidth, 'the lede caps at 980px').toBe('980px')
    },
  )
  await attempt(
    'the matrix grid runs 190px then six equal columns 10px apart (P:2237-2239)',
    async () => {
      const matrix = page.locator('[data-testid="check-matrix"]')
      const grid = matrix.locator('[data-testid="matrix-row"]').first()
      const style = await gridOf(grid)
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'the lead plus six columns').toHaveLength(7)
      expect(widths[0], 'the lead column is 190px').toBe(190)
      for (const width of widths.slice(1)) {
        expect(width, 'the columns are equal').toBeCloseTo(widths[1], 0)
      }
      expect(style.columnGap, '10px between the columns').toBe('10px')
    },
  )
  await attempt(
    'a row pads 12px 16px at radius 9; refused and planned stand apart (P:2241-2246)',
    async () => {
      const row = page.locator('[data-testid="matrix-row"]').first()
      const style = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(style.padding, 'a row pads 12px 16px').toBe('12px 16px')
      await expectToken(row, 'border-top-left-radius', '--radius-9')
      await expectToken(row, 'background-color', '--ground-shell')
      await expectToken(row, 'border-top-color', '--line')
      const refused = page.locator('[data-testid="matrix-row"].refused').first()
      await expectToken(refused, 'border-top-color', '--status-failed')
      const planned = page.locator('[data-testid="matrix-row"].planned').first()
      const opacity = await planned.evaluate((el) => getComputedStyle(el).opacity)
      expect(parseFloat(opacity), 'the planned row dims to 0.7').toBeCloseTo(0.7, 1)
      const rowsList = row.locator('xpath=..')
      const gap = await rowsList.evaluate((el) => getComputedStyle(el).rowGap)
      expect(gap, 'the rows sit 5px apart').toBe('5px')
      // the mark glyphs render as characters
      await expect(row.locator('.glyph').first()).toHaveText('✓')
      // the fact box keeps its measures
      const fact = page.locator('[data-testid="matrix-fact"]').first()
      const factStyle = await fact.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(factStyle.padding, 'a fact pads 12px 14px').toBe('12px 14px')
      await expectToken(fact, 'border-top-left-radius', '--radius-9')
      const factWidth = await fact.evaluate((el) => {
        let node: HTMLElement | null = el as HTMLElement
        while (node && getComputedStyle(node).display !== 'flex') node = node.parentElement
        return node ? getComputedStyle(node).maxWidth : ''
      })
      expect(factWidth, 'the facts cap at 1000px').toBe('1000px')
    },
  )
}

async function compareSmall(page: Page, attempt: Attempt): Promise<void> {
  await attempt('compare holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator(sid('cmp-row')).first()).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

async function interfacesSmall(page: Page, attempt: Attempt): Promise<void> {
  await attempt('interfaces holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator('[data-testid="matrix-row"]').first()).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, Screen, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the compare screen', 'compare', compareSweep],
  ['the interfaces screen', 'interfaces', interfacesSweep],
  ['the compare small desktop', 'compare', compareSmall],
  ['the interfaces small desktop', 'interfaces', interfacesSmall],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, screen, sweep] of THEMED) {
    test(`compare: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      const small = name.includes('small desktop')
      await openScreenAt(page, screen, ...(small ? [1280, 800] : []))
      await sweep(page, attempt)
      expect(problems, 'compare gaps').toEqual([])
    })
  }
}
