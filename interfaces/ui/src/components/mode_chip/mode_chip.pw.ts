import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-mode_chip-${profile}`

test('chain mode renders neutral chip', async ({ page }) => {
  // clause: MODE_CHIP-1
  await page.goto('/')
  const chip = page.locator(`${at('chain')} .cmp-mode-chip`)
  await expect(chip).toHaveClass(/cmp-mode-chip-chain/)
  await expect(chip).toHaveText('Chain')
})

test('swarm mode renders the running colour on transparent ground', async ({ page }) => {
  // clause: MODE_CHIP-2
  await page.goto('/')
  const chip = page.locator(`${at('swarm')} .cmp-mode-chip`)
  await expect(chip).toHaveClass(/cmp-mode-chip-swarm/)
  await expect(chip).toHaveText('Swarm')
  const bg = await chip.evaluate((el) => {
    const probe = document.createElement('div')
    probe.style.backgroundColor = 'transparent'
    el.appendChild(probe)
    const wanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return { got: getComputedStyle(el).backgroundColor, wanted }
  })
  expect(bg.got, 'mode chips carry no tinted fill').toBe(bg.wanted)
  const borderColor = await chip.evaluate((el) => getComputedStyle(el).borderTopColor)
  const borderProbe = await chip.evaluate((el) => {
    const probe = document.createElement('div')
    probe.style.borderTopColor = 'var(--status-running)'
    el.appendChild(probe)
    const value = getComputedStyle(probe).borderTopColor
    probe.remove()
    return value
  })
  expect(borderColor).toBe(borderProbe)
})

test('unknown mode renders raw value', async ({ page }) => {
  // clause: MODE_CHIP-3
  await page.goto('/')
  const chip = page.locator(`${at('unknown')} .cmp-mode-chip`)
  await expect(chip).toHaveClass(/cmp-mode-chip-unknown/)
  await expect(chip).toHaveText('hybrid_graph')
})

test('every chip reads sans on transparent ground with token borders', async ({ page }) => {
  // clause: MODE_CHIP-4
  // clause: MODE_CHIP-1
  await page.goto('/')
  const cases: Array<[string, string, string]> = [
    ['chain', '--line', '--ink-muted'],
    ['unknown', '--line', '--ink-muted'],
    ['swarm', '--status-running', '--status-running'],
  ]
  for (const [profile, borderToken, textToken] of cases) {
    const chip = page.locator(`${at(profile)} .cmp-mode-chip`)
    const style = await chip.evaluate(
      (el, { borderToken, textToken }) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        el.appendChild(probe)
        const resolved = (declaration: string) => {
          probe.style.cssText = declaration
          return {
            border: getComputedStyle(probe).borderTopColor,
            text: getComputedStyle(probe).color,
            background: getComputedStyle(probe).backgroundColor,
          }
        }
        const border = resolved(`border-top-color: var(${borderToken})`).border
        const text = resolved(`color: var(${textToken})`).text
        const transparent = resolved('background-color: transparent').background
        probe.remove()
        return {
          size: s.fontSize,
          family: s.fontFamily,
          radius: s.borderTopLeftRadius,
          background: s.backgroundColor,
          borderColor: s.borderTopColor,
          color: s.color,
          border,
          text,
          transparent,
        }
      },
      { borderToken, textToken },
    )
    expect(style.family, `${profile} font family`).toContain('sans')
    expect(style.background, `${profile} background must be transparent`).toBe(style.transparent)
    expect(style.borderColor, `${profile} border colour must resolve ${borderToken}`).toBe(
      style.border,
    )
    expect(style.color, `${profile} text colour must resolve ${textToken}`).toBe(style.text)
  }
})
