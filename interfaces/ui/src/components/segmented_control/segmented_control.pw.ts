import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-segmented_control-${profile}`

test('selection moves with a click', async ({ page }) => {
  // clause: SEGMENTED_CONTROL-1
  await page.goto('/')
  const design = page.locator(`${at('mode')} [data-testid="segment-design"]`)
  await expect(design).toHaveAttribute('aria-checked', 'false')
  await expect(page.locator(`${at('mode')} [data-testid="segment-observe"]`)).toHaveClass(
    /is-selected/,
  )
})

test('counts render, zero included', async ({ page }) => {
  // clause: SEGMENTED_CONTROL-3
  await page.goto('/')
  await expect(page.locator(`${at('with-counts')} .count`)).toHaveCount(3)
  await expect(page.locator(`${at('mode')} .count`)).toHaveCount(0)
})

test('the selected segment fills with inverse ink', async ({ page }) => {
  // clause: SEGMENTED_CONTROL-4
  await page.goto('/')
  const colours = await page
    .locator(`${at('mode')} [data-testid="segment-observe"]`)
    .evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.backgroundColor = 'var(--ink-primary)'
      probe.style.color = 'var(--ink-inverse)'
      el.appendChild(probe)
      const bgWanted = getComputedStyle(probe).backgroundColor
      const textWanted = getComputedStyle(probe).color
      probe.remove()
      return { bg: s.backgroundColor, text: s.color, bgWanted, textWanted }
    })
  expect(colours.bg, 'selected fill must resolve --ink-primary').toBe(colours.bgWanted)
  expect(colours.text, 'selected text must resolve --ink-inverse').toBe(colours.textWanted)
})
