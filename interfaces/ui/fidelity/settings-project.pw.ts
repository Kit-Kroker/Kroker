import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { settingsOk } from './fixtures'

// T1906: the settings project pages (V:settings-project; v14 §§13, 13.1;
// FR-ID-012..015, FR-ID-020..024; FR-X-018; P:862-917). The nav frame and
// the three project pages — members, who decides, connected resources —
// over the settings fixtures. The theme rides openScreen.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Section = 'members' | 'deciders' | 'connected-resources'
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

async function openSettings(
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
    scenario: settingsOk.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('settings-view')).waitFor({ state: 'visible' })
}

async function navSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the nav is a 236px frame with its right line (P:864-868)', async () => {
    const nav = page.locator('[aria-label="Settings"]')
    const frame = await box(nav)
    expect(frame.width, 'the nav is 236px wide').toBe(236)
    const navStyle = await nav.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, right: s.borderRightWidth }
    })
    expect(navStyle.padding, 'the nav pads 28px 12px').toBe('28px 12px')
    expect(navStyle.right, 'the nav keeps a right line').toBe('1px')
    await expectToken(nav, 'border-right-color', '--line')
  })
  await attempt(
    'the group labels and the items read their sizes; the page lifts (P:868-876)',
    async () => {
      const group = page.locator(sid('nav-group-project'))
      const groupStyle = await group.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding }
      })
      expect(groupStyle.padding, 'a group label pads 14px 10px 6px').toBe('14px 10px 6px')
      await expectToken(group, 'font-size', '--text-xs')
      await expectToken(group, 'color', '--ink-muted')
      const item = page.locator(sid('nav-members'))
      const itemStyle = await item.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(itemStyle.padding, 'a nav item pads 8px 10px').toBe('8px 10px')
      expect(itemStyle.radius, 'a nav item rounds at radius md').toBe('8px')
      await expectToken(item, 'font-size', '--text-md')
      await expectToken(item, 'background-color', '--ground-raised')
      expect(await item.getAttribute('aria-current')).toBe('page')
      const idle = page.locator(sid('nav-people'))
      expect(await idle.getAttribute('aria-current')).toBeNull()
    },
  )
}

async function membersSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the content pads 28px 40px 56px under a 24px heading (P:878-882)', async () => {
    const view = page.locator(sid('settings-view'))
    const content = view.locator('> :not([aria-label="Settings"])').first()
    const padding = await content.evaluate((el) => getComputedStyle(el).padding)
    expect(padding, 'the content pads 28px 40px 56px').toBe('28px 40px 56px')
    const title = page.locator(sid('settings-title'))
    await expectType(title, { size: 24, weight: 600 })
    const sub = page.locator(sid('settings-sub'))
    await expectToken(sub, 'font-size', '--text-13-5')
    await expectToken(sub, 'color', '--ink-secondary')
    const subWidth = await sub.evaluate((el) => getComputedStyle(el).maxWidth)
    expect(subWidth, 'the sub caps at 900px').toBe('900px')
  })
  await attempt('a member row is a 34px grid card on the shell ground (P:888-896)', async () => {
    const row = page.locator('[data-testid="member-row"]').first()
    const list = row.locator('xpath=..')
    const listWidth = await list.evaluate((el) => getComputedStyle(el).maxWidth)
    expect(listWidth, 'the members list caps at 1000px').toBe('1000px')
    const rowGap = await list.evaluate((el) =>
      getComputedStyle(el).rowGap === 'normal'
        ? getComputedStyle(el).gap
        : getComputedStyle(el).rowGap,
    )
    expect(rowGap, 'the rows sit 6px apart').toBe('6px')
    const style = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.columnGap, padding: s.padding }
    })
    const tracks = style.columns.split(' ').map(parseFloat)
    expect(tracks, 'avatar, name, role, decides, change').toHaveLength(5)
    expect(tracks[0], 'the avatar track is 34px').toBe(34)
    expect(tracks[2], 'the role track is 180px').toBe(180)
    expect(tracks[3], 'the decides track is 200px').toBe(200)
    expect(tracks[4], 'the change track is 90px').toBe(90)
    expect(style.gap, '14px between the cells').toBe('14px')
    expect(style.padding, 'a row pads 10px 14px').toBe('10px 14px')
    await expectToken(row, 'border-top-left-radius', '--radius-10')
    await expectToken(row, 'border-top-color', '--line')
    await expectToken(row, 'background-color', '--ground-shell')
    const avatar = row.locator('[data-testid="member-avatar"]')
    const tile = await box(avatar)
    expect(tile.width, 'the avatar is 30px wide').toBe(30)
    expect(tile.height, 'the avatar is 30px tall').toBe(30)
    await expectToken(avatar, 'border-top-left-radius', '--radius-9')
  })
}

async function decidersSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the deciders grid runs 1.2fr 150px 1fr 1fr with the same chrome (P:898-903)',
    async () => {
      const row = page.locator(sid('decider-gate.plan'))
      const style = await gridOf(row)
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'four tracks').toHaveLength(4)
      expect(widths[1], 'the role track is 150px').toBe(150)
      expect(widths[2]).toBeCloseTo(widths[3], 0)
      expect(style.gap, '14px between the cells').toBe('14px')
      await expectToken(row, 'border-top-left-radius', '--radius-10')
      await expectToken(row, 'border-top-color', '--line')
      await expectToken(row, 'background-color', '--ground-shell')
      // the kind reads mono
      const kind = page.locator('[data-testid^="decider-kind-"]').first()
      await expectToken(kind, 'font-family', '--font-mono')
    },
  )
}

async function resourcesSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the group cards sit in two equal tracks, capped at 1000px (P:905-915)',
    async () => {
      const card = page.locator('[data-testid^="resources-group-"]').first()
      const grid = card.locator('xpath=..')
      const style = await gridOf(grid)
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'two equal tracks').toHaveLength(2)
      expect(widths[0]).toBeCloseTo(widths[1], 0)
      expect(style.gap, '12px between the cards').toBe('12px')
      const gridWidth = await grid.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(gridWidth, 'the grid caps at 1000px').toBe('1000px')
      const cardStyle = await card.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(cardStyle.padding, 'a card pads 14px 16px').toBe('14px 16px')
      await expectToken(card, 'border-top-left-radius', '--radius-lg')
      await expectToken(card, 'border-top-color', '--line')
      await expectToken(card, 'background-color', '--ground-shell')
      const dot = page.locator('[data-testid^="resource-status-"][data-status="connected"]').first()
      const dotBox = await box(dot)
      expect(dotBox.width, 'the status dot is 7px wide').toBe(7)
      expect(dotBox.height, 'the status dot is 7px tall').toBe(7)
      await expectToken(dot, 'background-color', '--status-done')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the members page holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator('[data-testid="member-row"]').first()).toBeVisible()
    const frame = await box(page.locator('[aria-label="Settings"]'))
    expect(frame.width, 'the nav stays 236px').toBe(236)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

async function bindSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the bind form keeps a usable resource field at 1280', async () => {
    await page.locator(sid('bind-open-code')).click()
    const field = await box(page.locator(sid('bind-resource-input')))
    expect(field.width, 'the resource field is at least 160px').toBeGreaterThanOrEqual(160)
  })
}

/** The grid a locator's element lays its children out in, read back in px. */
function gridOf(locator: ReturnType<Page['locator']>) {
  return locator.evaluate((el) => ({
    columns: getComputedStyle(el).gridTemplateColumns,
    gap: getComputedStyle(el).columnGap,
  }))
}

const THEMED: Array<[string, Section, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the members page', 'members', navSweep],
  ['the members page chrome', 'members', membersSweep],
  ['the deciders page', 'deciders', decidersSweep],
  ['the connected resources', 'connected-resources', resourcesSweep],
  ['the small desktop', 'members', smallSweep],
  ['the narrow bind form', 'connected-resources', bindSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, section, sweep] of THEMED) {
    test(`settings-project: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop' || name === 'the narrow bind form')
        await openSettings(page, section, theme, 1280, 800)
      else await openSettings(page, section, theme)
      await sweep(page, attempt)
      expect(problems, 'settings-project gaps').toEqual([])
    })
  }
}
