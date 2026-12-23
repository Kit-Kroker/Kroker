import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { settingsCompany } from './fixtures'

// T1908: the company pages (V:settings-company; v14 §§13.2, 16.4;
// FR-CON-001..003, FR-CON-010..013; FR-X-018; P:966-1071, 2598-2623).
// People, Integrations, Models and keys, Where data lives. The theme rides
// openScreen. Colours via tokens only.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Section = 'people' | 'integrations' | 'models-keys' | 'data'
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

async function openCompany(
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
    scenario: settingsCompany.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('settings-view')).waitFor({ state: 'visible' })
}

async function peopleSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the people list caps at 1000px on the 34px grid (P:888-896)', async () => {
    const row = page.locator('[data-testid="person-row"]').first()
    const list = row.locator('xpath=..')
    const listWidth = await list.evaluate((el) => getComputedStyle(el).maxWidth)
    expect(listWidth, 'the list caps at 1000px').toBe('1000px')
    const style = await row.evaluate((el) => getComputedStyle(el).gridTemplateColumns)
    const tracks = style.split(' ').map(parseFloat)
    expect(tracks, 'initials, name, title, projects').toHaveLength(4)
    expect(tracks[0], 'the initials track is 34px').toBe(34)
    expect(tracks[1], 'the name track is 180px').toBe(180)
    expect(tracks[2], 'the title track is 170px').toBe(170)
  })
}

async function integrationsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the integration cards run three equal tracks on the shell ground (P:974-990)',
    async () => {
      const card = page.locator('[data-testid^="connection-card-"]').first()
      const grid = card.locator('xpath=..')
      const style = await gridOf(grid)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'three equal tracks').toHaveLength(3)
      for (const track of tracks) expect(track, 'equal tracks').toBeCloseTo(tracks[0], 0)
      expect(style.gap, '10px between the cards').toBe('10px')
      const cardStyle = await card.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(cardStyle.padding, 'a card pads 12px 14px').toBe('12px 14px')
      await expectToken(card, 'border-top-left-radius', '--radius-10')
      await expectToken(card, 'background-color', '--ground-shell')
      const attention = page.locator('[data-testid="connection-card-con_slack"]')
      await expectToken(attention, 'border-top-color', '--status-waiting')
      const status = attention.locator(sid('card-status'))
      await expect(status).toHaveText('Needs attention')
      expect(await status.getAttribute('data-tone')).toBe('waiting')
    },
  )
  await attempt('the connect modal opens 580 wide (P:2598-2612)', async () => {
    await page.locator(sid('card-action-linear')).click()
    const frame = await box(page.locator(sid('connect-modal')))
    expect(frame.width, 'the modal is 580 wide').toBe(580)
    await page.keyboard.press('Escape')
  })
}

async function modelsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the source cards run three tracks; the routing rows keep their five (P:1031-1064)',
    async () => {
      const card = page.locator('[data-testid^="provider-card-"]').first()
      const grid = card.locator('xpath=..')
      const style = await gridOf(grid)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'three equal tracks').toHaveLength(3)
      expect(style.gap, '10px between the cards').toBe('10px')
      const routing = page.locator('[data-testid^="route-"]').first()
      const routingGrid = await gridOf(routing)
      const routingTracks = routingGrid.columns.split(' ').map(parseFloat)
      expect(routingTracks, 'role, model, source, fallback, check').toHaveLength(5)
      expect(routingTracks[0], 'the role track is 130px').toBe(130)
      expect(routingTracks[2], 'the source track is 160px').toBe(160)
      expect(routingGrid.gap, '12px between the cells').toBe('12px')
    },
  )
  await attempt('the add-provider modal opens 640 wide (P:2598-2623)', async () => {
    await page.locator(sid('add-provider-btn')).click()
    const modal = page.locator(sid('add-provider-modal'))
    const frame = await box(modal)
    expect(frame.width, 'the modal is 640 wide').toBe(640)
    await expectType(modal.locator('h2, [role="heading"]').first(), { weight: 600 })
    await page.keyboard.press('Escape')
  })
}

async function dataSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the two plane cards sit side by side at radius lg (P:1050-1064)', async () => {
    const control = page.locator(sid('plane-control'))
    const data = page.locator(sid('plane-data'))
    const pair = control.locator('xpath=..')
    const style = await gridOf(pair)
    const tracks = style.columns.split(' ').map(parseFloat)
    expect(tracks, 'two equal tracks').toHaveLength(2)
    expect(tracks[0]).toBeCloseTo(tracks[1], 0)
    expect(style.gap, '12px between the planes').toBe('12px')
    for (const card of [control, data]) {
      await expectToken(card, 'border-top-left-radius', '--radius-lg')
    }
    const rows = page.locator('[data-testid="plane-row"]')
    await expect(rows).toHaveCount(11)
    const width = await pair.evaluate((el) => getComputedStyle(el).maxWidth)
    expect(width, 'the data block caps at 1100px').toBe('1100px')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  const ready: Array<[Section, string]> = [
    ['integrations', '[data-testid^="connection-card-"]'],
    ['people', '[data-testid="person-row"]'],
    ['models-keys', '[data-testid^="route-"]'],
    ['data', '[data-testid="plane-row"]'],
  ]
  for (const [section, selector] of ready) {
    await attempt(`${section} holds at 1280 with no sideways scroll (NFR-P7-13)`, async () => {
      await page.evaluate((s) => (window.location.hash = `#/settings/${s}`), section)
      await expect(page.locator(selector).first()).toBeVisible()
      // the page and the pane that scrolls inside the shell
      const over = await page.evaluate(() => {
        const body = document.querySelector('.settings-body')
        const root = document.documentElement
        return [root.scrollWidth - root.clientWidth, body ? body.scrollWidth - body.clientWidth : 0]
      })
      expect(Math.max(...over), 'no sideways scroll').toBeLessThanOrEqual(1)
    })
  }
}

/** The grid a locator's element lays its children out in, read back in px. */
function gridOf(locator: ReturnType<Page['locator']>) {
  return locator.evaluate((el) => ({
    columns: getComputedStyle(el).gridTemplateColumns,
    gap: getComputedStyle(el).columnGap,
  }))
}

const THEMED: Array<[string, Section, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the people page', 'people', peopleSweep],
  ['the integrations page', 'integrations', integrationsSweep],
  ['the models and keys page', 'models-keys', modelsSweep],
  ['the where data lives page', 'data', dataSweep],
  ['the small desktop', 'integrations', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, section, sweep] of THEMED) {
    test(`settings-company: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openCompany(page, section, theme, 1280, 800)
      else await openCompany(page, section, theme)
      await sweep(page, attempt)
      expect(problems, 'settings-company gaps').toEqual([])
    })
  }
}
