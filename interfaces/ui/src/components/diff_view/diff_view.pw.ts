import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-diff_view-${profile}`

test('header shows path and line delta counts', async ({ page }) => {
  // clause: DIFF_VIEW-1
  await page.goto('/')
  const root = page.locator(`${at('mixed')} .cmp-diff-view`)
  await expect(root.locator('.path')).toHaveText('brain/hypotheses/exp-118.md')
  await expect(root.locator('.adds')).toHaveText('+1')
  await expect(root.locator('.removes')).toHaveText('−1')
})

test('add and remove lines carry distinct classes and prefixes', async ({ page }) => {
  // clause: DIFF_VIEW-2
  await page.goto('/')
  const root = page.locator(`${at('mixed')} .cmp-diff-view`)
  await expect(root.locator('.cmp-diff-line-add .prefix')).toHaveText('+')
  await expect(root.locator('.cmp-diff-line-remove .prefix')).toHaveText('−')
})

test('line-number profile renders gutters', async ({ page }) => {
  // clause: DIFF_VIEW-3
  await page.goto('/')
  const gutters = page.locator(`${at('with-line-numbers')} .gutter`)
  await expect(gutters).toHaveCount(6)
})

test('empty profile renders empty state', async ({ page }) => {
  // clause: DIFF_VIEW-4
  await page.goto('/')
  await expect(page.locator(`${at('empty')} .cmp-diff-empty`)).toHaveText('No changes')
})

test('diff lines read as v14 rows', async ({ page }) => {
  // clause: DIFF_VIEW-2
  // clause: DIFF_VIEW-5
  await page.goto('/')
  const root = page.locator(`${at('mixed')} .cmp-diff-view`)
  const lineStyle = await root
    .locator('.cmp-diff-line')
    .first()
    .evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.color = 'var(--ink-primary)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).color
      probe.remove()
      return {
        size: parseFloat(s.fontSize),
        family: s.fontFamily,
        lineHeight: parseFloat(s.lineHeight),
        colour: s.color,
        wanted,
      }
    })
  expect(lineStyle.family, 'line family').toContain('IBM Plex Mono')
  expect(lineStyle.lineHeight / lineStyle.size, 'line height ratio').toBeCloseTo(1.55, 2)
  expect(lineStyle.colour, 'line text must resolve --ink-primary').toBe(lineStyle.wanted)

  const add = await root.locator('.cmp-diff-line-add').evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.backgroundColor = 'var(--status-done-tint)'
    el.appendChild(probe)
    const wanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return { background: s.backgroundColor, wanted }
  })
  expect(add.background, 'add line must resolve --status-done-tint').toBe(add.wanted)

  const remove = await root.locator('.cmp-diff-line-remove').evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.backgroundColor = 'var(--status-failed-tint)'
    el.appendChild(probe)
    const wanted = getComputedStyle(probe).backgroundColor
    probe.remove()
    return { background: s.backgroundColor, wanted }
  })
  expect(remove.background, 'remove line must resolve --status-failed-tint').toBe(remove.wanted)
})
