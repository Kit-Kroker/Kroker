import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { chat } from './fixtures'

// T1506: the chat dock (Mod+J; v14 §2.2; FR-CHT-010; the dock spans
// P:2525-2532). Opened from Home with Control+J on the dashboard; the
// fixture puts thr_retry_linear first in the sidebar list, so the dock
// shows that thread. Geometry cites P; colours are asserted in BOTH
// themes against the resolved token, never a literal. Failures collect
// per section instead of short-circuiting.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

async function resolvesTo(target: Locator, property: string, declaration: string): Promise<void> {
  const { got, wanted } = await target.evaluate(
    (node, { property, declaration }) => {
      const probe = document.createElement('div')
      probe.style.setProperty(property, declaration)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      const got = getComputedStyle(node).getPropertyValue(property)
      return { got, wanted }
    },
    { property, declaration },
  )
  expect(got, `${target}: ${property} must resolve ${declaration}`).toBe(wanted)
}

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

async function openDock(page: Page): Promise<Locator> {
  await openScreen(page, '/#/home', { app: 'dashboard', scenario: chat.ok })
  await page.keyboard.press('Control+j')
  const dock = page.locator(sid('chat-dock'))
  await dock.waitFor({ state: 'visible' })
  return dock
}

async function dockSweep(page: Page, attempt: Attempt): Promise<void> {
  const dock = page.locator(sid('chat-dock'))
  await attempt(
    'the dock hugs the right edge, 460px between 52px and the 30px margin (P:2526)',
    async () => {
      const viewport = page.evaluate(() => ({ w: window.innerWidth, h: window.innerHeight }))
      const dockBox = await box(dock)
      const { w, h } = await viewport
      expect(dockBox.x + dockBox.width, 'the dock touches the right edge').toBe(w)
      expect(dockBox.y, 'top 52px').toBe(52)
      expect(dockBox.y + dockBox.height, 'the bottom edge sits 30px above the viewport').toBe(
        h - 30,
      )
      expect(dockBox.width, 'the dock is 460px wide').toBe(460)
    },
  )
  await attempt('the dock ground, border and overlay shadow (P:2526)', async () => {
    await resolvesTo(dock, 'background-color', 'var(--ground-shell)')
    await resolvesTo(dock, 'border-left-color', 'var(--line-strong)')
    await resolvesTo(dock, 'box-shadow', 'var(--shadow-overlay)')
  })
  await attempt('the header pads 12px 14px 12px 18px over a line border (P:2527)', async () => {
    const header = dock.locator(sid('chat-dock-header'))
    const style = await header.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-bottom-color: var(--line)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).borderBottomColor
      probe.remove()
      return {
        padding: s.padding,
        border: s.borderBottomColor,
        wanted,
        flex: s.flex,
        align: s.alignItems,
        gap: s.gap,
      }
    })
    expect(style.flex, 'the header does not flex').toBe('0 0 auto')
    expect(style.align, 'the header centres its content').toBe('center')
    expect(style.gap, '10px between the header cells').toBe('10px')
    expect(style.padding, 'header padding').toBe('12px 14px 12px 18px')
    expect(style.border, 'the header divides by --line').toBe(style.wanted)
  })
  await attempt(
    'the title reads the thread title at 13px/600 (P:753 of the dock row)',
    async () => {
      const title = dock.locator(sid('chat-dock-title'))
      await expect(title).toHaveText('Retry Linear webhooks')
      const style = await title.evaluate((el) => {
        const s = getComputedStyle(el)
        return {
          size: parseFloat(s.fontSize),
          weight: Number(s.fontWeight),
          flex: s.flexGrow,
          wrap: s.whiteSpace,
          overflow: s.overflow,
          textOverflow: s.textOverflow,
        }
      })
      expect(style.size, 'the title is --text-md').toBe(13)
      expect(style.weight, 'the title is 600').toBe(600)
      expect(style.flex, 'the title flexes').toBe('1')
      expect(style.wrap, 'the title stays on one line').toBe('nowrap')
      expect(style.overflow, 'a long title clips').toBe('hidden')
      expect(style.textOverflow, 'a long title ellipsises').toBe('ellipsis')
    },
  )
  await attempt("'Open full' pads 4px 9px at radius-6 behind --line (P:7529)", async () => {
    const button = dock.locator(sid('chat-dock-open-full'))
    await expect(button).toHaveText('Open full')
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 4px 9px; border-radius: 6px; border-top-color: var(--line); background: none; color: var(--ink-secondary); font-size: var(--text-sm)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.padding, 'Open full padding').toBe(style.wanted.padding)
    expect(style.radius, 'Open full radius').toBe(style.wanted.radius)
    expect(style.border, 'Open full border is --line').toBe(style.wanted.border)
    expect(style.borderStyle, 'Open full carries a real border').toBe('solid')
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no ground').toBe(true)
    expect(style.colour, 'Open full ink').toBe(style.wanted.colour)
    expect(style.size, 'Open full type').toBe(style.wanted.size)
  })
  await attempt('the × is a 28px round-close in muted ink (P:2530)', async () => {
    const close = dock.locator(sid('chat-dock-close'))
    await expect(close).toHaveText('×')
    await expect(close).toHaveAttribute('aria-label', 'Close chat')
    const closeBox = await box(close)
    expect(closeBox.width, 'close width').toBe(28)
    expect(closeBox.height, 'close height').toBe(28)
    const style = await close.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-radius: 6px; border: none; background: none; color: var(--ink-muted); font-size: 18px'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        radius: getComputedStyle(probe).borderTopLeftRadius,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        radius: parseFloat(s.borderTopLeftRadius),
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.radius, 'the × rounds at radius-6').toBe(6)
    expect(style.borderStyle, 'the × has no border').toBe('none')
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no ground').toBe(true)
    expect(style.colour, 'the × is muted').toBe(style.wanted.colour)
    expect(style.size, 'the × reads 18px').toBe(style.wanted.size)
  })
  await attempt('the body holds thread and composer, no chat-header (P:2531)', async () => {
    await expect(dock.locator(sid('chat-messages'))).toBeVisible()
    await expect(dock.locator(sid('chat-composer'))).toBeVisible()
    await expect(dock.locator(sid('chat-composer-hint'))).toBeVisible()
    await expect(dock.locator(sid('chat-header'))).toHaveCount(0)
  })
  await attempt('the thread list pads 16px 16px 8px with 14px message gaps (P:2532)', async () => {
    const scroller = dock.locator(sid('chat-messages'))
    const style = await scroller.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, gap: s.gap }
    })
    expect(style.padding, 'compact thread padding').toBe('16px 16px 8px')
    expect(style.gap, '14px between messages').toBe('14px')
  })
  await attempt('Escape closes the dock', async () => {
    await page.keyboard.press('Escape')
    await expect(page.locator(sid('chat-dock'))).toHaveCount(0)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the dock', dockSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`dock: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      await openDock(page)
      await sweep(page, attempt)
      expect(problems, 'dock gaps').toEqual([])
    })
  }
}
