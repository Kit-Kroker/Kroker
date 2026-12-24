import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { agentBuilder } from './fixtures'

// T2105: the agent builder overlay (V:agent-builder; v14 §10; FR-BLD-001..005,
// FR-FAC-033; P:2261-2360). Opened through Agents → Duplicate. The overlay's
// ground, the header, the right pane, the chat column and the message
// bubbles, measured on the served fixtures. The theme rides openScreen.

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

async function openBuilder(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/factory?tab=agents', {
    app: 'dashboard',
    scenario: agentBuilder.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('agent-item-def_reviewer')).waitFor({ state: 'visible' })
  await page.locator(sid('agent-duplicate')).click()
  await page.locator(sid('agent-builder-modal')).waitFor({ state: 'visible' })
}

async function overlaySweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the overlay covers the viewport on --ground-canvas; the header pads 14px 24px over --line',
    async () => {
      const overlay = page.locator(sid('agent-builder-modal'))
      const box = await overlay.boundingBox()
      const viewport = page.viewportSize()
      expect(box?.width ?? 0, 'the overlay spans the width').toBeGreaterThanOrEqual(
        viewport?.width ?? 0,
      )
      expect(box?.height ?? 0, 'the overlay spans the height').toBeGreaterThanOrEqual(
        viewport?.height ?? 0,
      )
      await expectToken(overlay, 'background-color', '--ground-canvas')
      const header = page.locator(sid('builder-title')).locator('xpath=..')
      await expect(header).toHaveCSS('padding', '14px 24px')
      await expectToken(header, 'border-bottom-color', '--line')
    },
  )
  await attempt(
    'the right pane is 540px on --ground-shell; the chat column caps at 680px',
    async () => {
      const pane = page.locator(sid('builder-pane'))
      await expect(pane).toBeVisible()
      const width = await pane.evaluate((el) => getComputedStyle(el).width)
      expect(width, 'the pane stays 540px').toBe('540px')
      await expectToken(pane, 'background-color', '--ground-shell')
      const chat = page.locator(sid('builder-chat'))
      const max = await chat.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(max, 'the chat column caps at 680px').toBe('680px')
    },
  )
  await attempt('the name input reads 20px at weight 600 in the mono face', async () => {
    const name = page.locator(sid('builder-name'))
    await expect(name).toBeVisible()
    const style = await name.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: s.fontSize, weight: s.fontWeight, family: s.fontFamily }
    })
    expect(style.size, 'the name is 20px').toBe('20px')
    expect(style.weight, 'the name weighs 600').toBe('600')
    expect(style.family.toLowerCase(), 'the name is mono').toContain('mono')
  })
}

async function bubblesSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the chat carries suggestion chips and a person message', async () => {
    const chip = page.locator(sid('builder-chip')).first()
    await expect(chip).toBeVisible()
    await expect(chip).toHaveCSS('border-top-left-radius', '16px')
    await expectToken(chip, 'border-top-color', '--line-strong')
    await page.locator(sid('builder-input')).fill('use opus')
    await page.locator(sid('builder-input')).press('Enter')
    const person = page.locator('[data-testid="builder-msg"].is-person').first()
    await expect(person).toBeVisible()
    const pStyle = await person.evaluate((el) => {
      const s = getComputedStyle(el)
      return { radius: s.borderTopLeftRadius }
    })
    expect(pStyle.radius, 'person bubbles round 12px').toBe('12px')
    await expectToken(person, 'background-color', '--ground-raised')
  })
  await attempt('a selected option reads ink on the inverse', async () => {
    const option = page.locator(`${sid('builder-access-read')}[aria-pressed="true"]`)
    await expect(option).toBeVisible()
    await expectToken(option, 'background-color', '--ink-primary')
    await expectToken(option, 'color', '--ink-inverse')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the pane narrows but keeps 420px at 1280; no sideways scroll', async () => {
    const pane = page.locator(sid('builder-pane'))
    await expect(pane).toBeVisible()
    const width = await pane.evaluate((el) => getComputedStyle(el).width)
    expect(parseFloat(width), 'the pane keeps at least 420px').toBeGreaterThanOrEqual(420)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the overlay', overlaySweep],
  ['the chat bubbles', bubblesSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`agent-builder: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openBuilder(page, theme, 1280, 800)
      else await openBuilder(page, theme)
      await sweep(page, attempt)
      expect(problems, 'agent-builder gaps').toEqual([])
    })
  }
}
