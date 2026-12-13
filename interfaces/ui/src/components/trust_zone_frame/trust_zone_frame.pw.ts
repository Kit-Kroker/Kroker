import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-trust_zone_frame-${profile}`

test('agent zone uses a dashed border', async ({ page }) => {
  // clause: TRUST_ZONE_FRAME-1
  await page.goto('/')
  const frame = page.locator(`${at('agent')} .cmp-trust-zone`)
  await expect(frame).toHaveClass(/cmp-trust-zone-agent/)
  const borderStyle = await frame.evaluate((el) => getComputedStyle(el).borderTopStyle)
  expect(borderStyle).toBe('dashed')
  await expect(frame.locator('.label')).toHaveText('Agent zone · agents may write')
})

test('system zone uses a solid border', async ({ page }) => {
  // clause: TRUST_ZONE_FRAME-2
  await page.goto('/')
  const frame = page.locator(`${at('system')} .cmp-trust-zone`)
  await expect(frame).toHaveClass(/cmp-trust-zone-system/)
  const borderStyle = await frame.evaluate((el) => getComputedStyle(el).borderTopStyle)
  expect(borderStyle).toBe('solid')
  await expect(frame.locator('.label')).toHaveText('System zone · only Kroker writes')
})

test('system zone displays verifier attribution', async ({ page }) => {
  // clause: TRUST_ZONE_FRAME-3
  await page.goto('/')
  await expect(page.locator(`${at('system-verified-kroker')} .cmp-trust-zone-verified`)).toHaveText(
    'Verified by Kroker',
  )
  await expect(page.locator(`${at('system-verified-person')} .cmp-trust-zone-verified`)).toHaveText(
    'Verified by Ann Martin',
  )
})
