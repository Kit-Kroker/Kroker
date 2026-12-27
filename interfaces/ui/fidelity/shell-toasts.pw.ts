import { expect, test, type Locator, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { meError, meUnauth, toastFail, type Scenario } from './fixtures'

// T1403: the shell frame, toasts and the D7 screens (v14 §1, §1.3; the
// shell frame spans P:28-31, the toast card P:2624-2627; the D7 screens
// share tokens + the settings-page pattern per D7 — no prototype drawing).
// Colours are asserted in BOTH themes against the resolved token; geometry
// is asserted here only. Failures collect per section.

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

async function shellFrame(page: Page, attempt: Attempt): Promise<void> {
  // P:28-31 — sidebar + main fill the viewport height; the main scrolls
  // (the document itself never scrolls) and takes the remaining width.
  const frame = await page.evaluate(() => {
    const doc = document.documentElement
    const sidebar = document.querySelector('.cmp-console-sidebar')
    const main = document.querySelector('.p7-main')
    const sidebarBox = sidebar?.getBoundingClientRect()
    const mainBox = main?.getBoundingClientRect()
    const probe = document.createElement('div')
    probe.style.overflowY = 'auto'
    main?.appendChild(probe)
    const overflow = main ? getComputedStyle(main).overflowY : ''
    probe.remove()
    return {
      viewportH: window.innerHeight,
      viewportW: window.innerWidth,
      sidebarHeight: sidebarBox?.height ?? 0,
      sidebarX: sidebarBox?.x ?? 0,
      sidebarW: sidebarBox?.width ?? 0,
      mainHeight: mainBox?.height ?? 0,
      mainX: mainBox?.x ?? 0,
      mainRight: mainBox ? mainBox.x + mainBox.width : 0,
      docScroll: doc.scrollHeight - doc.clientHeight,
      overflow,
    }
  })
  await attempt('shell frame geometry', async () => {
    expect(frame.sidebarHeight, 'the sidebar fills the viewport height').toBe(frame.viewportH)
    expect(frame.mainHeight, 'the main fills the viewport height').toBe(frame.viewportH)
    expect(frame.docScroll, 'the document itself never scrolls').toBe(0)
  })
  await attempt('main takes the remaining width', async () => {
    expect(frame.mainX, 'main starts at the sidebar edge').toBe(frame.sidebarX + frame.sidebarW)
    expect(frame.mainRight, 'main reaches the viewport right edge').toBe(frame.viewportW)
    expect(frame.overflow, 'the main scrolls').toBe('auto')
  })
}

async function failedToast(page: Page, attempt: Attempt): Promise<void> {
  // P:2624-2627 — submit the composer against a failing POST so the shell's
  // failed toast renders; FR-X-012: role alert.
  await attempt('composer submits and fails', async () => {
    await page.locator(sid('home-composer-input')).fill('Retry Linear webhooks on a 5xx')
    await page.locator(sid('home-composer-submit')).click()
  })
  const toast = page.locator('[data-testid="toast"]')
  await attempt('the failed toast renders with its role and colours', async () => {
    await expect(toast).toBeVisible()
    await expect(toast).toHaveClass(/cmp-toast-failed/)
    await expect(toast).toHaveAttribute('role', 'alert')
    await resolvesTo(toast, 'background-color', 'var(--status-failed)')
    await resolvesTo(toast, 'color', 'var(--ink-inverse)')
  })
  const stack = page.locator('.cmp-toasts')
  await attempt('the stack is fixed, centred, 52px up and above overlays', async () => {
    const placement = await stack.evaluate(
      (el, viewportW) => {
        const s = getComputedStyle(el)
        const box = el.getBoundingClientRect()
        const centre = box.x + box.width / 2
        const bottomGap = window.innerHeight - (box.y + box.height)
        return {
          position: s.position,
          bottom: s.bottom,
          centreOffset: Math.abs(centre - viewportW / 2),
          bottomGap,
          z: Number(s.zIndex),
        }
      },
      await page.evaluate(() => window.innerWidth),
    )
    expect(placement.position, 'the stack is fixed').toBe('fixed')
    expect(placement.bottom, 'the stack sits at bottom 52px').toBe('52px')
    expect(placement.centreOffset, 'the stack is horizontally centred').toBeLessThan(2)
    expect(placement.z, 'the stack sits above the palette (70) and modals (60)').toBeGreaterThan(70)
  })
  await attempt('toast card metrics', async () => {
    // clause: TOASTS-5
    const s = await toast.evaluate((el) => {
      const cs = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-family: var(--font-sans); font-weight: 500'
      el.appendChild(probe)
      const wanted = {
        family: getComputedStyle(probe).fontFamily,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        top: cs.paddingTop,
        left: cs.paddingLeft,
        accent: cs.borderLeftWidth,
        size: cs.fontSize,
        family: cs.fontFamily,
        weight: cs.fontWeight,
        maxWidth: cs.maxWidth,
        radius: cs.borderTopLeftRadius,
        shadow: cs.boxShadow,
        wanted,
      }
    })
    expect(s.top, 'toast padding top').toBe('10px')
    expect(s.left, 'toast padding left').toBe('16px')
    expect(s.accent, 'no left accent border').toBe('0px')
    expect(s.size, 'toast font size').toBe('13px')
    expect(s.family, 'toast family').toBe(s.wanted.family)
    expect(s.weight, 'toast weight').toBe(s.wanted.weight)
    expect(s.maxWidth, 'toast max-width').toBe('900px')
    expect(s.radius, 'toast radius').toBe('9px')
    await resolvesTo(toast, 'box-shadow', 'var(--shadow-overlay)')
  })
}

async function screens(page: Page, attempt: Attempt): Promise<void> {
  // D7 — sign-in (401): full-height canvas, centred card, K mark, heading,
  // copy, primary-button sign-in link.
  await openScreen(page, '/', { app: 'dashboard', scenario: meUnauth })
  await attempt('sign-in screen: card and contents', async () => {
    const card = page.locator(sid('signin-page'))
    await expect(card).toBeVisible()
    const s = await card.evaluate((el) => {
      const cs = getComputedStyle(el)
      const mark = el.querySelector('.mark')
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-radius: var(--radius-14); background-color: var(--ground-shell); border-top-color: var(--line)'
      el.appendChild(probe)
      const wanted = {
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        border: getComputedStyle(probe).borderTopColor,
      }
      probe.remove()
      return {
        radius: cs.borderTopLeftRadius,
        bg: cs.backgroundColor,
        border: cs.borderTopColor,
        wanted,
        mark: mark
          ? {
              width: parseFloat(getComputedStyle(mark).width),
              height: parseFloat(getComputedStyle(mark).height),
              radius: getComputedStyle(mark).borderTopLeftRadius,
              bg: getComputedStyle(mark).backgroundColor,
              colour: getComputedStyle(mark).color,
              text: mark.textContent,
            }
          : null,
      }
    })
    expect(s.radius, 'card radius').toBe('14px')
    expect(s.bg, 'card ground').toBe(s.wanted.bg)
    expect(s.border, 'card border').toBe(s.wanted.border)
    expect(s.mark, 'the K mark renders').toBeTruthy()
    expect(s.mark!.text, 'the K mark reads K').toBe('K')
    expect(s.mark!.width, 'K mark box width').toBe(26)
    expect(s.mark!.height, 'K mark box height').toBe(26)
    expect(s.mark!.radius, 'K mark radius').toBe('7px')
    const mark = page.locator(`${sid('signin-page')} .mark`)
    await resolvesTo(mark, 'background-color', 'var(--ink-primary)')
    await resolvesTo(mark, 'color', 'var(--ground-shell)')
  })
  await attempt('sign-in heading, copy and link', async () => {
    const heading = await page
      .locator(`${sid('signin-page')} h1, ${sid('signin-page')} h2`)
      .first()
      .evaluate((el) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        probe.style.cssText = 'font-size: 20px; font-weight: 600'
        el.appendChild(probe)
        const wanted = {
          size: getComputedStyle(probe).fontSize,
          weight: getComputedStyle(probe).fontWeight,
        }
        probe.remove()
        return { text: el.textContent, size: s.fontSize, weight: s.fontWeight, wanted }
      })
    expect(heading.text, 'the heading is present').toBeTruthy()
    expect(heading.size, 'heading size').toBe(heading.wanted.size)
    expect(heading.weight, 'heading weight').toBe(heading.wanted.weight)
    const link = page.locator(`${sid('signin-page')} a`).first()
    await resolvesTo(link, 'background-color', 'var(--ink-primary)')
    await resolvesTo(link, 'color', 'var(--ink-inverse)')
  })
}

async function errorScreen(page: Page, attempt: Attempt): Promise<void> {
  // D7 — identity read fails → the error screen: message in failed ink with
  // role alert.
  await openScreen(page, '/', { app: 'dashboard', scenario: meError })
  await attempt('error screen: message and role', async () => {
    const err = page.locator(sid('p7-error'))
    await expect(err).toBeVisible()
    await expect(err).toHaveAttribute('role', 'alert')
    await resolvesTo(err, 'color', 'var(--status-failed)')
  })
}

const SWEEPS: Array<[string, Scenario, string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  [
    'the shell frame and the failed toast',
    toastFail,
    '/',
    async (page, attempt) => {
      await shellFrame(page, attempt)
      await failedToast(page, attempt)
    },
  ],
  [
    'the sign-in screen',
    meUnauth,
    '/',
    async (page, attempt) => {
      await screens(page, attempt)
    },
  ],
  [
    'the error screen',
    meError,
    '/',
    async (page, attempt) => {
      await errorScreen(page, attempt)
    },
  ],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, scenario, path, sweep] of SWEEPS) {
    test(`shell: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openScreen(page, path, { app: 'dashboard', theme, scenario })
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'shell gaps').toEqual([])
    })
  }
}
