import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-filter_chip-${profile}`

test('selected chip is pressed', async ({ page }) => {
  // clause: FILTER_CHIP-1
  await page.goto('/')
  await expect(page.locator(`${at('selected')} [data-testid="filter-chip"]`)).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(page.locator(`${at('unselected')} [data-testid="filter-chip"]`)).toHaveAttribute(
    'aria-pressed',
    'false',
  )
})

test('zero count renders', async ({ page }) => {
  // clause: FILTER_CHIP-3
  await page.goto('/')
  await expect(page.locator(`${at('zero')} .count`)).toHaveText('0')
  await expect(page.locator(`${at('disabled')} .count`)).toHaveCount(0)
})

test('chips resolve the v14 tokens', async ({ page }) => {
  // clause: FILTER_CHIP-4
  await page.goto('/')
  const chipStyle = async (profile: string, fill: string, border: string, text: string) =>
    page.locator(`${at(profile)} [data-testid="filter-chip"]`).evaluate(
      (el, { fill, border, text }) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        probe.style.backgroundColor = fill
        probe.style.borderTopColor = border
        probe.style.color = text
        el.appendChild(probe)
        const bgWanted = getComputedStyle(probe).backgroundColor
        const borderWanted = getComputedStyle(probe).borderTopColor
        const textWanted = getComputedStyle(probe).color
        probe.remove()
        return {
          bg: s.backgroundColor,
          border: s.borderTopColor,
          text: s.color,
          bgWanted,
          borderWanted,
          textWanted,
        }
      },
      { fill, border, text },
    )
  // selected: fill and border --ink-primary, text --ink-inverse
  const selected = await chipStyle(
    'selected',
    'var(--ink-primary)',
    'var(--ink-primary)',
    'var(--ink-inverse)',
  )
  expect(selected.bg, 'selected fill must resolve --ink-primary').toBe(selected.bgWanted)
  expect(selected.border, 'selected border must resolve --ink-primary').toBe(selected.borderWanted)
  expect(selected.text, 'selected text must resolve --ink-inverse').toBe(selected.textWanted)
  const unselected = await chipStyle(
    'unselected',
    '--ink-secondary',
    '--ink-secondary',
    '--ink-secondary',
  )
  expect(unselected.text, 'unselected text').toBe(unselected.textWanted)
})
