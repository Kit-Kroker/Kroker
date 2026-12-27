import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-toggle_switch-${profile}`

test('the on profile is checked and labelled', async ({ page }) => {
  // clause: TOGGLE_SWITCH-1
  // clause: TOGGLE_SWITCH-4
  await page.goto('/')
  const sw = page.locator(`${at('on')} button`)
  await expect(sw).toHaveAttribute('role', 'switch')
  await expect(sw).toHaveAttribute('aria-checked', 'true')
  await expect(sw).toHaveAttribute('aria-label', 'Pin the thread')
  await expect(sw.locator('.track')).toHaveClass(/is-on/)
  await expect(sw.locator('.knob')).toHaveCount(1)
})

test('the off profile is unchecked', async ({ page }) => {
  // clause: TOGGLE_SWITCH-1
  await page.goto('/')
  await expect(page.locator(`${at('off')} button`)).toHaveAttribute('aria-checked', 'false')
})

test('a disabled switch is locked', async ({ page }) => {
  // clause: TOGGLE_SWITCH-2
  await page.goto('/')
  await expect(page.locator(`${at('disabled')} button`)).toBeDisabled()
})
