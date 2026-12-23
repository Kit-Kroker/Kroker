import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, openScreen } from './harness'
import { swarmBoard } from './fixtures'

// T2002: the swarm centre and right columns (V:swarm-board; v14 §5.5;
// FR-SWM-033..036; FR-X-018; P:1410-1450). The read-only board, the merge
// gate banner, the right column with its steer box at the foot. The theme
// rides openScreen; colours via tokens, literals via toHaveCSS.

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
  state: 'ok' | 'paused',
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/runs/feature-search-dark-launch', {
    app: 'dashboard',
    scenario: swarmBoard[state],
    theme,
    width,
    height,
  })
  await page.locator(sid('swarm-board')).waitFor({ state: 'visible' })
}

async function boardSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('five board columns in a grid 10px apart (P:1410-1424)', async () => {
    const grid = page.locator(sid('swarm-col-open')).locator('xpath=..')
    const { columns, gap } = await grid.evaluate((el) => ({
      columns: getComputedStyle(el).gridTemplateColumns,
      gap: getComputedStyle(el).gap,
    }))
    const tracks = columns.split(' ').map(parseFloat)
    expect(tracks, 'five columns').toHaveLength(5)
    for (const track of tracks) expect(track, 'equal columns').toBeCloseTo(tracks[0], 0)
    expect(gap, '10px between the columns').toBe('10px')
    await expect(page.locator('[data-testid^="swarm-col-"]')).toHaveCount(5 + 5 + 5) // column, count and zone hooks
  })
  await attempt('a card rounds at radius md on the shell ground (P:1416-1421)', async () => {
    const card = page.locator('[data-testid="swarm-task-T-02"]')
    await expect(card).toBeVisible()
    await expectToken(card, 'border-top-left-radius', '--radius-md')
    await expectToken(card, 'background-color', '--ground-shell')
    await expect(card.locator('[data-testid="task-lease"]')).toContainText('lease until')
    await expect(
      page.locator('[data-testid="swarm-task-T-04"] [data-testid="task-diverged"]'),
    ).toHaveText('authoritative status differs')
  })
  await attempt(
    'the merge gate banner carries the waiting border at radius 10 (P:1430-1436)',
    async () => {
      const banner = page.locator(sid('swarm-merge-gate-banner'))
      await expect(banner).toContainText('Reached the merge gate')
      await expectToken(banner, 'border-top-color', '--status-waiting')
      const radius = await banner.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
      expect(radius, 'the banner rounds at 10px').toBe('10px')
      const approve = page.locator(sid('swarm-approve-merge'))
      await expect(approve).toHaveText('Approve merge')
      await expect(approve).toBeEnabled() // Ann is a tech lead and sits in waiting_on
    },
  )
}

async function rejectionSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the rejection banner sits on the waiting tint (P:1425-1429)', async () => {
    const banner = page.locator(sid('swarm-rejection-banner'))
    await expect(banner).toContainText('builder-2 read flagged v7 in the Brain notes')
    await expect(banner).toContainText('The swarm waits until it is reverted.')
    await expectToken(banner, 'background-color', '--status-waiting-tint')
    await expect(banner.locator('a')).toContainText('Review the edit in Brain →')
  })
}

async function rightSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the right column is exactly 380px with a left line (P:1442-1450)', async () => {
    const right = page.locator(sid('swarm-right'))
    const frame = await box(right)
    expect(frame.width, 'the right column is exactly 380px').toBe(380)
    await expectToken(right, 'border-left-color', '--line')
  })
  await attempt('the steer box sits at the foot of the right column (P:1445-1450)', async () => {
    const right = page.locator(sid('swarm-right'))
    const steer = page.locator(sid('swarm-steer'))
    const steerBox = await box(steer)
    const rightBox = await box(right)
    expect(
      steerBox.y + steerBox.height,
      'the steer box closes the right column',
    ).toBeGreaterThanOrEqual(rightBox.y + rightBox.height - 2)
    await expectToken(steer, 'border-top-color', '--line')
    const chips = steer.locator('[data-testid^="swarm-steer-to-"]')
    await expect(chips.first()).toHaveText('Whole swarm')
    const footnote = steer.getByText('Delivered at the agent’s next claim')
    await expect(footnote).toBeVisible()
  })
  await attempt('the activity list scrolls inside itself', async () => {
    const list = page.locator(sid('swarm-activity'))
    const scroller = await list.evaluate((el) => {
      const node = [el, ...Array.from(el.querySelectorAll<HTMLElement>('*'))].find((n) => {
        const s = getComputedStyle(n)
        return s.overflowY === 'auto' || s.overflowY === 'scroll'
      })
      return node ? getComputedStyle(node).overflowY : ''
    })
    expect(scroller, 'the activity scrolls inside its own box').toBe('auto')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the swarm view holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator(sid('swarm-board'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, 'ok' | 'paused', (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the board and the gate', 'ok', boardSweep],
  ['the rejection banner', 'paused', rejectionSweep],
  ['the right column', 'ok', rightSweep],
  ['the small desktop', 'ok', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, state, sweep] of THEMED) {
    test(`swarm-board: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openSwarm(page, state, theme, 1280, 800)
      else await openSwarm(page, state, theme)
      await sweep(page, attempt)
      expect(problems, 'swarm-board gaps').toEqual([])
    })
  }
}
