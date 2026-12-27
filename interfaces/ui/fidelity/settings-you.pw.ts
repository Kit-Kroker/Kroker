import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { settingsYou } from './fixtures'

// T1909: the You pages (V:settings-you; v14 §§13.3, 16.4; FR-ID-033,
// FR-ID-040..043; FR-X-014, FR-X-018; P:1072-1098). My agents (MCP) with
// its connect card and token rows, and Organization in its community
// edition. The theme rides openScreen; sections change by hash.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Section = 'my-agents' | 'organization'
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

async function openYou(
  page: Page,
  section: Section,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, `/#/settings/${section}`, {
    app: 'dashboard',
    scenario: settingsYou.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('settings-view')).waitFor({ state: 'visible' })
}

async function myAgentsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the page caps at 1000px; the connect card is a shell tile (P:1073-1080)',
    async () => {
      const view = page.locator(sid('settings-my-agents'))
      const width = await view.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(width, 'the page caps at 1000px').toBe('1000px')
      const card = page.locator(sid('mcp-card'))
      const cardStyle = await card.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(cardStyle.padding, 'the mcp card pads 16px 18px').toBe('16px 18px')
      await expectToken(card, 'border-top-left-radius', '--radius-lg')
      await expectToken(card, 'background-color', '--ground-shell')
      const command = page.locator(sid('mcp-command'))
      await expect(command).toContainText('claude mcp add --transport http kroker')
      await expectToken(command, 'font-family', '--font-mono')
    },
  )
  await attempt(
    'a token row is a four-track card with a failing revoke (P:1088-1096)',
    async () => {
      const row = page.locator('[data-testid="pat-row"]').first()
      const style = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, gap: s.columnGap, padding: s.padding }
      })
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'name, scope, used+expires, revoke').toHaveLength(4)
      expect(tracks[1], 'the scope track is 200px').toBe(200)
      expect(tracks[2], 'the used track is 120px').toBe(120)
      expect(tracks[3], 'the revoke track is 90px').toBe(90)
      expect(style.gap, '14px between the cells').toBe('14px')
      expect(style.padding, 'a row pads 10px 14px').toBe('10px 14px')
      await expectToken(row, 'border-top-left-radius', '--radius-10')
      const revoke = row.locator('[data-testid^="pat-revoke-"]')
      await expectToken(revoke, 'color', '--status-failed')
      const scope = row.locator(sid('pat-scope'))
      await expect(scope).toHaveText('Billing, Search')
      const flag = row.locator(sid('pat-decision-flag'))
      await expect(flag).toHaveText('answers decisions')
    },
  )
}

async function orgSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the organization page caps at 1000px and reads community (P:1099)', async () => {
    const view = page.locator(sid('settings-organization'))
    const width = await view.evaluate((el) => getComputedStyle(el).maxWidth)
    expect(width, 'the page caps at 1000px').toBe('1000px')
    const edition = page.locator(sid('edition-label'))
    await expect(edition).toHaveText('Community')
    const adds = page.locator(sid('enterprise-adds'))
    await expect(adds).toContainText('What Enterprise adds')
    const items = adds.locator('li')
    await expect(items).toHaveCount(9)
    await expect(page.locator(sid('never-paid'))).toContainText('never paid')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'both pages hold at 1280 with no sideways scroll, by hash (NFR-P7-13)',
    async () => {
      await expect(page.locator(sid('mcp-card'))).toBeVisible()
      const doc = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }))
      expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
      // sections change by setting the hash, never a goto
      await page.evaluate(() => {
        window.location.hash = '#/settings/organization'
      })
      await page.locator(sid('settings-organization')).waitFor({ state: 'visible' })
      const after = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }))
      expect(after.scroll, 'no sideways scroll on the second page').toBeLessThanOrEqual(
        after.client + 1,
      )
    },
  )
}

const THEMED: Array<[string, Section, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the my-agents page', 'my-agents', myAgentsSweep],
  ['the organization page', 'organization', orgSweep],
  ['the small desktop', 'my-agents', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, section, sweep] of THEMED) {
    test(`settings-you: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openYou(page, section, theme, 1280, 800)
      else await openYou(page, section, theme)
      await sweep(page, attempt)
      expect(problems, 'settings-you gaps').toEqual([])
    })
  }
}
