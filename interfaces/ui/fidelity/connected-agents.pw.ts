import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { connectedAgents } from './fixtures'

// T2005: the Connected-agents tab (V:connected-agents; v14 §8.5; FR-GW-002,
// FR-GW-008, FR-GW-015..017, FR-X-018; P:1113-1153). The session rows' grid,
// the revoked fade, and the connect panel's two columns, measured on the
// served fixtures. The theme rides openScreen; colours via tokens.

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

async function openConnected(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/factory?tab=connected-agents', {
    app: 'dashboard',
    scenario: connectedAgents.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('connected-agents-view')).waitFor({ state: 'visible' })
  await page.locator('[data-testid^="agent-session-"]').first().waitFor({ state: 'visible' })
}

function gridOf(locator: ReturnType<Page['locator']>) {
  return locator.evaluate((el) => ({
    columns: getComputedStyle(el).gridTemplateColumns,
    gap: getComputedStyle(el).columnGap,
  }))
}

async function rowsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'a session row runs 24px 170px 150px 130px flex 200px 90px, capped at 1300px (P:1137)',
    async () => {
      const row = page.locator('[data-testid^="agent-session-"]').first()
      await expect(row).toBeVisible()
      const list = row.locator('xpath=..')
      const width = await list.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(width, 'the session list caps at 1300px').toBe('1300px')
      const style = await gridOf(row)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'avatar, who, behalf, where, tools, quotas, state').toHaveLength(7)
      expect(tracks[0], 'the avatar track is 24px').toBe(24)
      expect(tracks[1], 'the who track is 170px').toBe(170)
      expect(tracks[2], 'the behalf track is 150px').toBe(150)
      expect(tracks[3], 'the where track is 130px').toBe(130)
      expect(tracks[5], 'the quotas track is 200px').toBe(200)
      expect(tracks[6], 'the state track is 90px').toBe(90)
      expect(style.gap, '14px between the cells').toBe('14px')
      const rowStyle = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(rowStyle.padding, 'a row pads 12px 14px').toBe('12px 14px')
      await expectToken(row, 'border-top-left-radius', '--radius-10')
      await expectToken(row, 'background-color', '--ground-shell')
    },
  )
  await attempt(
    'the revoked row sits at opacity 0.55 and Revoke reads --status-failed (P:1149)',
    async () => {
      const off = page.locator(sid('agent-session-ses_off_01'))
      await expect(off).toBeVisible()
      const opacity = await off.evaluate((el) => getComputedStyle(el).opacity)
      expect(opacity, 'the revoked row fades to 0.55').toBe('0.55')
      await expectToken(page.locator(sid('revoke-session-ses_live_01')), 'color', '--status-failed')
    },
  )
}

async function panelSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the connect panel runs two equal columns 20px apart on --ground-shell with the strong line (P:1122)',
    async () => {
      await page.locator(sid('connect-toggle')).click()
      const panel = page.locator(sid('connect-agent-panel'))
      await expect(panel).toBeVisible()
      const style = await gridOf(panel)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'the panel holds two columns').toHaveLength(2)
      expect(Math.abs(tracks[0] - tracks[1]), 'the two columns are equal').toBeLessThanOrEqual(1)
      expect(style.gap, '20px between the columns').toBe('20px')
      await expectToken(panel, 'border-top-color', '--line-strong')
      await expectToken(panel, 'background-color', '--ground-shell')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the tab holds at 1280: no sideways scroll, every row fits, panel opens (NFR-P7-13)',
    async () => {
      await page.locator(sid('connect-toggle')).click()
      await expect(page.locator(sid('connect-agent-panel'))).toBeVisible()
      const doc = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }))
      expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
      const view = await page
        .locator(sid('connected-agents-view'))
        .evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }))
      expect(view.scroll, 'the tab does not scroll sideways').toBeLessThanOrEqual(view.client + 1)
      const rows = page.locator('[data-testid^="agent-session-"]')
      const count = await rows.count()
      expect(count, 'the three fixture sessions render').toBe(3)
      for (let i = 0; i < count; i += 1) {
        const fit = await rows.nth(i).evaluate((el) => el.scrollWidth <= el.clientWidth)
        expect(fit, `row ${i} does not overflow`).toBe(true)
      }
    },
  )
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the session rows', rowsSweep],
  ['the connect panel', panelSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`connected-agents: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openConnected(page, theme, 1280, 800)
      else await openConnected(page, theme)
      await sweep(page, attempt)
      expect(problems, 'connected-agents gaps').toEqual([])
    })
  }
}
