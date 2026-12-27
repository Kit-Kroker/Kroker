import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { swarmLeft } from './fixtures'

// T2001: the swarm run's header and left column (V:swarm-left; v14 §5.5;
// FR-SWM-030..032; FR-X-018; P:1374-1425). The header with its bound tiles,
// the criteria matrix and the roster over one served swarm run. The theme
// rides openScreen. Colours via tokens only.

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

async function openSwarm(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/runs/feature-search-dark-launch', {
    app: 'dashboard',
    scenario: swarmLeft.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('swarm-header')).waitFor({ state: 'visible' })
}

async function headerSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the header pads 20px 28px 14px over a bottom line (P:1374-1386)', async () => {
    const header = page.locator(sid('swarm-header'))
    const style = await header.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, line: s.borderBottomWidth }
    })
    expect(style.padding, 'the header pads 20px 28px 14px').toBe('20px 28px 14px')
    expect(style.line, 'the header keeps a bottom line').toBe('1px')
    const goal = page.locator(sid('swarm-goal'))
    await expect(goal).toHaveText('Launch dark mode behind a flag')
    await expectType(goal, { size: 22, weight: 600 })
    const state = page.locator(sid('swarm-state'))
    await expect(state).toHaveText('at the merge gate')
    await expect(state).toHaveAttribute('data-tone', 'waiting')
  })
  await attempt('the three bound tiles are exactly 150px at radius 9 (P:1386)', async () => {
    const tiles = page.locator('[data-testid^="swarm-bound-"]')
    await expect(tiles).toHaveCount(3)
    for (const i of [0, 1, 2]) {
      const tile = await box(tiles.nth(i))
      expect(tile.width, 'a bound tile is exactly 150px wide').toBe(150)
      await expectToken(tiles.nth(i), 'border-top-left-radius', '--radius-9')
      await expectToken(tiles.nth(i), 'background-color', '--ground-shell')
    }
    const gap = await tiles
      .first()
      .locator('xpath=..')
      .evaluate((el) => getComputedStyle(el).gap)
    expect(gap, '10px between the tiles').toBe('10px')
    // the warned budget bar reads the waiting fill
    const warnBar = page.locator(`${sid('swarm-bound-budget')} [data-testid="bound-bar"]`)
    await expect(warnBar).toHaveAttribute('data-pct', '91')
    await expect(warnBar).toHaveAttribute('data-warn', 'true')
    const fill = warnBar.locator('span').first()
    await expectToken(fill, 'background-color', '--status-waiting')
  })
}

async function leftSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the left column is exactly 330px with a right line; the right is 380px',
    async () => {
      const left = page.locator(sid('swarm-left'))
      const leftBox = await box(left)
      expect(leftBox.width, 'the left column is exactly 330px').toBe(330)
      await expectToken(left, 'border-right-color', '--line')
      const right = page.locator(sid('swarm-right'))
      const rightBox = await box(right)
      expect(rightBox.width, 'the right column is exactly 380px').toBe(380)
    },
  )
  await attempt(
    'the criteria matrix: dashed agent zone, solid system zone (P:1387-1398)',
    async () => {
      const rows = page.locator('[data-testid^="swarm-criterion-"]')
      await expect(rows).toHaveCount(5)
      const agent = page.locator('[data-testid="criterion-agent-zone"]').first()
      await expect(agent).toHaveCSS('border-left-style', 'dashed')
      const system = page.locator('[data-testid="criterion-system-zone"]').first()
      await expect(system).toHaveCSS('border-left-style', 'solid')
      await expect(page.locator(sid('criteria-footnote'))).toContainText(
        'Only the solid one counts.',
      )
    },
  )
  await attempt('the roster: a revoked slot dims to half (P:1399-1408)', async () => {
    const slots = page.locator('[data-testid^="roster-slot-"]')
    await expect(slots).toHaveCount(4)
    const revoked = page.locator('[data-testid="roster-slot-sess_04"]')
    const opacity = await revoked.evaluate((el) => getComputedStyle(el).opacity)
    expect(parseFloat(opacity), 'the revoked slot dims to 0.5').toBeCloseTo(0.5, 1)
    const live = page.locator('[data-testid="roster-slot-sess_01"]')
    const liveOpacity = await live.evaluate((el) => getComputedStyle(el).opacity)
    expect(parseFloat(liveOpacity)).toBeGreaterThan(0.9)
    await expect(live.locator('[data-testid="roster-claim"]')).toHaveText('claim: the load test')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the swarm view holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator(sid('swarm-header'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the header', headerSweep],
  ['the left column', leftSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`swarm-left: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openSwarm(page, theme, 1280, 800)
      else await openSwarm(page, theme)
      await sweep(page, attempt)
      expect(problems, 'swarm-left gaps').toEqual([])
    })
  }
}
