import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-mode_chip-${profile}`

test('chain mode renders neutral chip', async ({ page }) => {
  // clause: MODE_CHIP-1
  await page.goto('/')
  const chip = page.locator(`${at('chain')} .cmp-mode-chip`)
  await expect(chip).toHaveClass(/cmp-mode-chip-chain/)
  await expect(chip).toHaveText('Chain')
})

test('swarm mode renders running-tinted chip', async ({ page }) => {
  // clause: MODE_CHIP-2
  await page.goto('/')
  const chip = page.locator(`${at('swarm')} .cmp-mode-chip`)
  await expect(chip).toHaveClass(/cmp-mode-chip-swarm/)
  await expect(chip).toHaveText('Swarm')
  const bg = await chip.evaluate((el) => getComputedStyle(el).backgroundColor)
  expect(bg).not.toBe('')
  expect(bg.endsWith(', 0)')).toBe(false)
})

test('unknown mode renders raw value', async ({ page }) => {
  // clause: MODE_CHIP-3
  await page.goto('/')
  const chip = page.locator(`${at('unknown')} .cmp-mode-chip`)
  await expect(chip).toHaveClass(/cmp-mode-chip-unknown/)
  await expect(chip).toHaveText('hybrid_graph')
})
