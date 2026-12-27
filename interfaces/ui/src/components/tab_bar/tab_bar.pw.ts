import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-tab_bar-${profile}`

test('active tab carries tab-active', async ({ page }) => {
  // clause: TAB_BAR-1
  await page.goto('/')
  await expect(page.locator(`${at('run')} [data-testid="tab-board"]`)).toHaveClass(/tab-active/)
  await expect(page.locator(`${at('run')} .tab-active`)).toHaveCount(1)
})

test('zero count renders no badge', async ({ page }) => {
  // clause: TAB_BAR-3
  await page.goto('/')
  await expect(
    page.locator(`${at('run')} [data-testid="tab-gates"] [data-testid="tab-count"]`),
  ).toHaveText('1')
  await expect(
    page.locator(`${at('run')} [data-testid="tab-cost"] [data-testid="tab-count"]`),
  ).toHaveCount(0)
})

test('the bar is transparent and counts read as plain mono', async ({ page }) => {
  // clause: TAB_BAR-4
  await page.goto('/')
  const bar = await page.locator(`${at('run')} .cmp-tab-bar`).evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.backgroundColor = 'transparent'
    el.appendChild(probe)
    const transparent = getComputedStyle(probe).backgroundColor
    probe.remove()
    const count = el.querySelector('[data-testid="tab-count"]')
    const countStyle = count ? getComputedStyle(count) : null
    return {
      background: s.backgroundColor,
      transparent,
      countFamily: countStyle?.fontFamily ?? '',
      countBackground: countStyle?.backgroundColor ?? '',
    }
  })
  expect(bar.background, 'the bar must be transparent').toBe(bar.transparent)
  expect(bar.countFamily, 'the count reads mono').toContain('IBM Plex Mono')
  expect(bar.countBackground, 'the count has no pill background').toBe(bar.transparent)
})
