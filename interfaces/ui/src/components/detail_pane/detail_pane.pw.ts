import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-detail_pane-${profile}`

test('fields render in order with a dash for absent values', async ({ page }) => {
  // clause: DETAIL_PANE-2
  await page.goto('/')
  const values = page.locator(`${at('task')} [data-testid="detail-value"]`)
  await expect(values).toHaveCount(5)
  await expect(values.last()).toHaveText('—')
})

test('no fields, no grid', async ({ page }) => {
  // clause: DETAIL_PANE-4
  await page.goto('/')
  await expect(page.locator(`${at('title-only')} [data-testid="detail-fields"]`)).toHaveCount(0)
})

test('keys and values read in their muted and primary inks', async ({ page }) => {
  // clause: DETAIL_PANE-5
  await page.goto('/')
  const colours = await page.locator(`${at('task')} .fields`).evaluate((el) => {
    const k = getComputedStyle(el.querySelector('.k')!)
    const v = getComputedStyle(el.querySelector('.v')!)
    const probe = document.createElement('div')
    probe.style.cssText = 'color: var(--ink-muted); background: none'
    el.appendChild(probe)
    const muted = getComputedStyle(probe).color
    probe.style.color = 'var(--ink-primary)'
    const primary = getComputedStyle(probe).color
    probe.remove()
    return { key: k.color, value: v.color, muted, primary }
  })
  expect(colours.key, 'keys must resolve --ink-muted').toBe(colours.muted)
  expect(colours.value, 'values must resolve --ink-primary').toBe(colours.primary)
})
