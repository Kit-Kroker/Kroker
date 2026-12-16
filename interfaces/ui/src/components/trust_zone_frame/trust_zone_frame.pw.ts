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

test('zone labels read in the zone colour in sans', async ({ page }) => {
  // clause: TRUST_ZONE_FRAME-4
  // clause: TRUST_ZONE_FRAME-1
  // clause: TRUST_ZONE_FRAME-2
  await page.goto('/')
  const label = async (profile: string, token: string) => {
    const value = await page.locator(`${at(profile)} .label`).evaluate((el, token) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.color = `var(${token})`
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).color
      probe.remove()
      return { family: s.fontFamily, colour: s.color, wanted }
    }, token)
    expect(value.family, `${profile} label family`).toContain('sans')
    expect(value.colour, `${profile} label colour must resolve ${token}`).toBe(value.wanted)
  }
  await label('agent', '--status-running')
  await label('system', '--status-done')
})

test('frames are transparent with the zone borders', async ({ page }) => {
  // clause: TRUST_ZONE_FRAME-1
  // clause: TRUST_ZONE_FRAME-2
  await page.goto('/')
  const frame = async (profile: string, style: 'dashed' | 'solid', token: string) => {
    const value = await page.locator(`${at(profile)} .cmp-trust-zone`).evaluate((el, token) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.borderTopColor = `var(${token})`
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).borderTopColor
      probe.remove()
      const transparentProbe = document.createElement('div')
      transparentProbe.style.backgroundColor = 'transparent'
      el.appendChild(transparentProbe)
      const backgroundWanted = getComputedStyle(transparentProbe).backgroundColor
      transparentProbe.remove()
      return {
        background: s.backgroundColor,
        backgroundWanted,
        borderStyle: s.borderTopStyle,
        borderColor: s.borderTopColor,
        wanted,
      }
    }, token)
    expect(value.background, `${profile} background must be transparent`).toBe(
      value.backgroundWanted,
    )
    expect(value.borderStyle, `${profile} border style`).toBe(style)
    expect(value.borderColor, `${profile} border colour must resolve ${token}`).toBe(value.wanted)
  }
  await frame('agent', 'dashed', '--line-strong')
  await frame('system', 'solid', '--line')
})
