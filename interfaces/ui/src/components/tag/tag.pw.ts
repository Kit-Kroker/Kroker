import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-tag-${profile}`

test('tones and mono carry stable classes', async ({ page }) => {
  // clause: TAG-1
  await page.goto('/')
  await expect(page.locator(`${at('neutral')} .cmp-tag`)).toHaveClass(/cmp-tag-neutral/)
  await expect(page.locator(`${at('strong')} .cmp-tag`)).toHaveClass(/cmp-tag-strong/)
  await expect(page.locator(`${at('mono')} .cmp-tag`)).toHaveClass(/is-mono/)
})

test('tags resolve the v14 tokens', async ({ page }) => {
  // clause: TAG-4
  await page.goto('/')
  const neutral = await page.locator(`${at('neutral')} .cmp-tag`).evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.borderTopColor = 'var(--line-strong)'
    probe.style.color = 'var(--ink-secondary)'
    el.appendChild(probe)
    const borderWanted = getComputedStyle(probe).borderTopColor
    const textWanted = getComputedStyle(probe).color
    probe.remove()
    return { border: s.borderTopColor, text: s.color, borderWanted, textWanted }
  })
  expect(neutral.border, 'tag border must resolve --line-strong').toBe(neutral.borderWanted)
  expect(neutral.text, 'tag text must resolve --ink-secondary').toBe(neutral.textWanted)
  const strong = await page.locator(`${at('strong')} .cmp-tag`).evaluate((el) => {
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
  expect(strong.bg, 'strong fill must resolve --ink-primary').toBe(strong.bgWanted)
  expect(strong.text, 'strong text must resolve --ink-inverse').toBe(strong.textWanted)
  const family = await page
    .locator(`${at('mono')} .cmp-tag`)
    .evaluate((el) => getComputedStyle(el).fontFamily)
  expect(family, 'mono tag family').toContain('IBM Plex Mono')
})
