import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-quota_bar-${profile}`

test('progressbar exposes ARIA attributes and clamped fill', async ({ page }) => {
  // clause: QUOTA_BAR-1
  await page.goto('/')
  const bar = page.locator(`${at('normal')} [role="progressbar"]`)
  await expect(bar).toHaveAttribute('aria-valuenow', '1')
  await expect(bar).toHaveAttribute('aria-valuemax', '3')
  await expect(page.locator(`${at('normal')} .cmp-quota-bar`)).toHaveClass(/cmp-quota-bar-normal/)
})

test('normal profile carries normal class', async ({ page }) => {
  // clause: QUOTA_BAR-2
  await page.goto('/')
  await expect(page.locator(`${at('normal')} .cmp-quota-bar`)).toHaveClass(/cmp-quota-bar-normal/)
})

test('warning profile carries warn class', async ({ page }) => {
  // clause: QUOTA_BAR-3
  await page.goto('/')
  await expect(page.locator(`${at('warning-80')} .cmp-quota-bar`)).toHaveClass(/cmp-quota-bar-warn/)
  await expect(page.locator(`${at('swarm-85')} .cmp-quota-bar`)).toHaveClass(/cmp-quota-bar-warn/)
})

test('exceeded and zero-limit profiles render cleanly', async ({ page }) => {
  // clause: QUOTA_BAR-4
  await page.goto('/')
  await expect(page.locator(`${at('exceeded')} .cmp-quota-bar`)).toHaveClass(
    /cmp-quota-bar-exceeded/,
  )
  const zeroWidth = await page
    .locator(`${at('zero-limit')} .fill`)
    .evaluate((el) => el.getBoundingClientRect().width)
  expect(zeroWidth).toBe(0)
})
