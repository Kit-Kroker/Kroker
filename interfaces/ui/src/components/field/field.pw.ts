import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-field-${profile}`

test('label click focuses the control', async ({ page }) => {
  // clause: FIELD-1
  await page.goto('/')
  // The showcase also renders start_run_modal's and command_palette's open
  // profiles, whose fixed backdrop intercepts pointer events across the
  // page. Remove those articles so the label click is a real, unobstructed
  // user click.
  await page
    .locator(
      '#showcase-start_run_modal-open-filled, #showcase-start_run_modal-open-empty, #showcase-start_run_modal-with-budget-error, #showcase-command_palette-open',
    )
    .evaluateAll((els) => els.forEach((e) => e.remove()))
  await page.locator(`${at('with-hint')} label`).click()
  await expect(page.locator(`${at('with-hint')} [data-testid="field-control"]`)).toBeFocused()
})

test('error state is announced and replaces the hint', async ({ page }) => {
  // clause: FIELD-2
  await page.goto('/')
  await expect(page.locator(`${at('error')} [data-testid="field-control"]`)).toHaveAttribute(
    'aria-invalid',
    'true',
  )
  await expect(page.locator(`${at('error')} [role="alert"]`)).toHaveCount(1)
  await expect(page.locator(`${at('error')} [data-testid="field-hint"]`)).toHaveCount(0)
})

test('the label reads in secondary ink', async ({ page }) => {
  // clause: FIELD-5
  await page.goto('/')
  const label = await page.locator(`${at('with-hint')} .label`).evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.color = 'var(--ink-secondary)'
    el.appendChild(probe)
    const wanted = getComputedStyle(probe).color
    probe.remove()
    return { colour: s.color, wanted }
  })
  expect(label.colour, 'label colour must resolve --ink-secondary').toBe(label.wanted)
})
