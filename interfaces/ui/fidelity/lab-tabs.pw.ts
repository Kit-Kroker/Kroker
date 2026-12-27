import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { labTabs } from './fixtures'

// T2107: the lab's other tabs (V:lab-tabs; v14 §17.2-17.6; FR-LAB-011..014;
// P:1563-1624). The islands grid and its indented cards, the case-set cards,
// the rules rows and the health tiles, measured on the served fixtures. The
// theme rides openScreen.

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

async function openLab(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<Page> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/lab', {
    app: 'dashboard',
    scenario: labTabs.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('lab-view')).waitFor({ state: 'visible' })
  return page
}

async function islandsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the islands grid runs five equal tracks (P:1566)', async () => {
    await page.locator(sid('lab-tab-islands')).click()
    const grid = page.locator(sid('island-col-review')).locator('xpath=..')
    await expect(grid).toBeVisible()
    const tracks = await grid.evaluate((el) =>
      getComputedStyle(el)
        .gridTemplateColumns.split(' ')
        .map((t) => parseFloat(t)),
    )
    expect(tracks, 'five columns').toHaveLength(5)
    for (const track of tracks.slice(1)) {
      expect(Math.abs(track - tracks[0]), 'the tracks are equal').toBeLessThanOrEqual(1)
    }
  })
  await attempt(
    'a card rounds 8px on --ground-shell with the --line border; a child indents 14px (P:1573)',
    async () => {
      const root = page.locator(sid('island-exp-exp_a'))
      await expect(root).toBeVisible()
      await expectToken(root, 'border-top-left-radius', '--radius-md')
      await expectToken(root, 'border-top-color', '--line')
      await expectToken(root, 'background-color', '--ground-shell')
      const child = page.locator(sid('island-exp-exp_b'))
      await expect(child).toBeVisible()
      const indent = await child.evaluate((el) => el.style.marginLeft)
      expect(indent, 'the child card indents 14px').toBe('14px')
    },
  )
}

async function caseSetsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the case sets run three tracks capped at 1100px; a card rounds 12px on --ground-shell (P:1590)',
    async () => {
      await page.locator(sid('lab-tab-case-sets')).click()
      const grid = page.locator(sid('case-set-dev')).locator('xpath=..')
      await expect(grid).toBeVisible()
      const style = await grid.evaluate((el) => {
        const s = getComputedStyle(el)
        return { tracks: s.gridTemplateColumns.split(' ').length, max: s.maxWidth }
      })
      expect(style.tracks, 'three columns').toBe(3)
      expect(style.max, 'the grid caps at 1100px').toBe('1100px')
      const card = page.locator(sid('case-set-dev'))
      await expect(card).toBeVisible()
      await expectToken(card, 'border-top-color', '--line')
      await expectToken(card, 'background-color', '--ground-shell')
      await expect(card).toHaveCSS('border-top-left-radius', '12px')
    },
  )
}

async function rulesSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the rules block caps at 900px; the rows round 9px on --ground-shell with the --line border (P:1608)',
    async () => {
      await page.locator(sid('lab-tab-rules')).click()
      const rows = page.locator(sid('lab-rule-row'))
      await expect(rows.first()).toBeVisible()
      const block = rows.first().locator('xpath=..')
      const max = await block.evaluate((el) => {
        let node: HTMLElement | null = el as HTMLElement
        while (node && parseFloat(getComputedStyle(node).maxWidth) === 0) {
          node = node.parentElement
        }
        return node ? getComputedStyle(node).maxWidth : 'none'
      })
      expect(max, 'the rules block caps at 900px').toBe('900px')
      const row = rows.first()
      await expectToken(row, 'border-top-left-radius', '--radius-9')
      await expectToken(row, 'border-top-color', '--line')
      await expectToken(row, 'background-color', '--ground-shell')
    },
  )
}

async function healthSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the health grid runs three tracks capped at 1100px; a value reads 24px at weight 600 (P:1620)',
    async () => {
      await page.locator(sid('lab-tab-health')).click()
      const grid = page.locator(sid('health-tile-hidden_score')).locator('xpath=..')
      await expect(grid).toBeVisible()
      const style = await grid.evaluate((el) => {
        const s = getComputedStyle(el)
        return { tracks: s.gridTemplateColumns.split(' ').length, max: s.maxWidth }
      })
      expect(style.tracks, 'three columns').toBe(3)
      expect(style.max, 'the grid caps at 1100px').toBe('1100px')
      const value = page.locator(sid('health-tile-hidden_score')).locator(sid('health-value'))
      await expect(value).toBeVisible()
      const vStyle = await value.evaluate((el) => {
        const s = getComputedStyle(el)
        return { size: s.fontSize, weight: s.fontWeight }
      })
      expect(vStyle.size, 'the value is 24px').toBe('24px')
      expect(vStyle.weight, 'the value weighs 600').toBe('600')
      const bar = page.locator(sid('health-tile-hidden_score')).locator(sid('health-bar')).first()
      await expect(bar).toBeVisible()
      await expect(bar, 'the bars are 6px wide').toHaveCSS('width', '6px')
    },
  )
  await attempt('the rising cost tile reads its alarm note in the waiting colour', async () => {
    const note = page.locator(sid('health-tile-cost_per_point')).locator(sid('health-note'))
    await expect(note).toBeVisible()
    await expectToken(note, 'color', '--status-waiting')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the lab holds at 1280 without sideways scroll', async () => {
    await page.locator(sid('lab-tab-islands')).click()
    await expect(page.locator(sid('lab-islands-tab'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the islands', islandsSweep],
  ['the case sets', caseSetsSweep],
  ['the rules', rulesSweep],
  ['the health tiles', healthSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`lab-tabs: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openLab(page, theme, 1280, 800)
      else await openLab(page, theme)
      await sweep(page, attempt)
      expect(problems, 'lab-tabs gaps').toEqual([])
    })
  }
}
