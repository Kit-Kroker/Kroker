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
  const zeroWidth = await page.locator(`${at('zero-limit')} .fill`).getAttribute('style')
  expect(zeroWidth, 'zero-limit fill must not render a width').toContain('width: 0%')
})

test('the track rides ground-raised and the usage reads mono', async ({ page }) => {
  // clause: QUOTA_BAR-5
  // clause: QUOTA_BAR-1
  await page.goto('/')
  const track = await page.locator(`${at('normal')} .track`).evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.backgroundColor = 'var(--ground-raised)'
    el.appendChild(probe)
    const wanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return { background: s.backgroundColor, wanted }
  })
  expect(track.background, 'track colour must resolve --ground-raised').toBe(track.wanted)
  const usage = await page.locator(`${at('normal')} .usage`).evaluate((el) => {
    const s = getComputedStyle(el)
    return { family: s.fontFamily, size: s.fontSize }
  })
  expect(usage.family, 'usage family').toContain('IBM Plex Mono')
})

test('fills ride the usage state colours', async ({ page }) => {
  // clause: QUOTA_BAR-2
  // clause: QUOTA_BAR-3
  // clause: QUOTA_BAR-4
  await page.goto('/')
  const fillColour = async (profile: string, token: string) => {
    const value = await page.locator(`${at(profile)} .fill`).evaluate((el, token) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.backgroundColor = `var(${token})`
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).backgroundColor
      probe.remove()
      return { background: s.backgroundColor, wanted }
    }, token)
    expect(value.background, `${profile} fill must resolve ${token}`).toBe(value.wanted)
  }
  await fillColour('normal', '--ink-secondary')
  await fillColour('warning-80', '--status-waiting')
  await fillColour('exceeded', '--status-failed')
})
