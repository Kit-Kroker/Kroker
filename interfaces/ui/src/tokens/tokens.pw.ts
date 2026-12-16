import { test, expect } from '@playwright/test'

const THEME_SCOPES = [':root', '[data-theme="light"]']
// Theme-invariant families: values that never change with the theme, so
// TOKENS-3 does not ask the light scope to redeclare them. T1102 adds the
// v14 weight and width steps; without their families here the TOKENS-3
// test would demand light redeclarations of :root-only steps.
const INVARIANT = /^--(font|text|space|radius|weight|width)-/
const ALIAS = /^var\(--/

// Asserts that tokens RESOLVE, never what they resolve to.
test('every declared token resolves to a non-empty value', async ({ page }) => {
  // clause: TOKENS-1
  await page.goto('/')
  const unresolved = await page.evaluate(() => {
    const s = getComputedStyle(document.documentElement)
    const names = Array.from(document.styleSheets)
      .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
      .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule && r.selectorText === ':root')
      .flatMap((r) => Array.from(r.style).filter((p) => p.startsWith('--')))
    return names.filter((n) => s.getPropertyValue(n).trim() === '')
  })
  expect(unresolved).toEqual([])
})

test('no component ships a bare hex literal', async ({ page }) => {
  // clause: TOKENS-2
  await page.goto('/')
  const offenders = await page.evaluate(
    (scopes) =>
      Array.from(document.styleSheets)
        .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
        .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule)
        .filter(
          (r) => !scopes.includes(r.selectorText) && /#[0-9a-f]{3,8}\b/i.test(r.style.cssText),
        )
        .map((r) => r.selectorText),
    THEME_SCOPES,
  )
  expect(offenders).toEqual([])
})

test('light theme redeclares every themed token', async ({ page }) => {
  // clause: TOKENS-3
  await page.goto('/')
  const decl = await page.evaluate((scopes) => {
    const rules = Array.from(document.styleSheets)
      .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
      .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule)
    const of = (sel: string) =>
      rules
        .filter((r) => r.selectorText === sel)
        .flatMap((r) =>
          Array.from(r.style)
            .filter((p) => p.startsWith('--'))
            .map((p) => [p, r.style.getPropertyValue(p).trim()]),
        )
    return { dark: of(scopes[0]), light: of(scopes[1]).map(([p]) => p) }
  }, THEME_SCOPES)
  const themed = decl.dark.filter(([p, v]) => !INVARIANT.test(p) && !ALIAS.test(v)).map(([p]) => p)
  expect(themed.filter((p) => !decl.light.includes(p))).toEqual([])
})

test('deprecated names are aliases only', async ({ page }) => {
  // clause: TOKENS-4
  await page.goto('/')
  const raw = await page.evaluate(() => {
    const legacy =
      /^--(ground-[0-5]|line-faint|ink-(tertiary|identifier|faint|subtle|whisper)|accent.*|link|status-(blocked|quarantined|pending|skipped))$/
    return Array.from(document.styleSheets)
      .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
      .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule)
      .flatMap((r) =>
        Array.from(r.style)
          .filter((p) => legacy.test(p))
          .map((p) => r.style.getPropertyValue(p).trim()),
      )
      .filter((v) => !v.startsWith('var(--'))
  })
  expect(raw).toEqual([])
})

// v5 (018, R-10): the canvas token names. PIN: they must exist by name and
// resolve in both theme scopes before any component consumes them.
const V5_TOKENS = ['--ground-node', '--grid-dot', '--edge', '--ink-dim']

test('v5 canvas tokens resolve on :root', async ({ page }) => {
  // clause: TOKENS-1
  await page.goto('/')
  const unresolved = await page.evaluate((names) => {
    const s = getComputedStyle(document.documentElement)
    const declared = Array.from(document.styleSheets)
      .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
      .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule && r.selectorText === ':root')
      .flatMap((r) => Array.from(r.style))
    return names.filter((n) => !declared.includes(n) || s.getPropertyValue(n).trim() === '')
  }, V5_TOKENS)
  expect(unresolved).toEqual([])
})

test('v5 canvas tokens are redeclared and resolve under the light theme', async ({ page }) => {
  // clause: TOKENS-3
  await page.goto('/')
  const missing = await page.evaluate(
    ({ names, light }) => {
      document.documentElement.dataset.theme = 'light'
      const s = getComputedStyle(document.documentElement)
      const rules = Array.from(document.styleSheets)
        .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
        .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule)
      const lightNames = rules
        .filter((r) => r.selectorText === light)
        .flatMap((r) => Array.from(r.style))
      return names.filter((n) => !lightNames.includes(n) || s.getPropertyValue(n).trim() === '')
    },
    { names: V5_TOKENS, light: THEME_SCOPES[1] },
  )
  expect(missing).toEqual([])
})

// T1102 (TOKENS-5): the v14 scale — type, radius, weight and layout-width
// steps named by their value. Theme-invariant: they live on :root only,
// which is why INVARIANT above covers the weight and width families.
const V14_TOKENS = [
  '--text-9',
  '--text-9-5',
  '--text-10',
  '--text-10-5',
  '--text-11-5',
  '--text-12-5',
  '--text-13-5',
  '--text-14',
  '--text-16',
  '--text-18',
  '--text-19',
  '--text-20',
  '--text-22',
  '--text-24',
  '--text-30',
  '--text-48',
  '--radius-1',
  '--radius-2',
  '--radius-3',
  '--radius-5',
  '--radius-6',
  '--radius-7',
  '--radius-9',
  '--radius-10',
  '--radius-14',
  '--radius-16',
  '--radius-round',
  '--weight-regular',
  '--weight-medium',
  '--weight-semibold',
  '--weight-bold',
  '--width-460',
  '--width-560',
  '--width-900',
  '--width-980',
  '--width-1000',
  '--width-1100',
]

test('v14 scale tokens exist on :root and resolve', async ({ page }) => {
  // clause: TOKENS-5
  await page.goto('/')
  const unresolved = await page.evaluate((names) => {
    const s = getComputedStyle(document.documentElement)
    const declared = Array.from(document.styleSheets)
      .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
      .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule && r.selectorText === ':root')
      .flatMap((r) => Array.from(r.style))
    return names.filter((n) => !declared.includes(n) || s.getPropertyValue(n).trim() === '')
  }, V14_TOKENS)
  expect(unresolved).toEqual([])
})

test('every :root token resolves in both themes', async ({ page }) => {
  // clause: TOKENS-3
  await page.goto('/')
  const unresolved = await page.evaluate((scopes) => {
    const rules = Array.from(document.styleSheets)
      .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
      .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule)
    const rootNames = rules
      .filter((r) => r.selectorText === scopes[0])
      .flatMap((r) => Array.from(r.style))
      .filter((p) => p.startsWith('--'))
    const s = getComputedStyle(document.documentElement)
    const missing: string[] = []
    for (const n of rootNames) {
      if (s.getPropertyValue(n).trim() === '') missing.push(`dark: ${n}`)
    }
    document.documentElement.dataset.theme = 'light'
    for (const n of rootNames) {
      if (s.getPropertyValue(n).trim() === '') missing.push(`light: ${n}`)
    }
    return missing
  }, THEME_SCOPES)
  expect(unresolved).toEqual([])
})

// TOKENS-3 by name: the themed set — colours, the shadow and the backdrop —
// must be declared in BOTH theme scopes, not merely inherited, so a theme
// pass cannot silently drop one.
const THEMED_TOKENS = [
  '--ground-shell',
  '--ground-canvas',
  '--ground-raised',
  '--ground-node',
  '--grid-dot',
  '--edge',
  '--line',
  '--line-strong',
  '--ink-primary',
  '--ink-secondary',
  '--ink-muted',
  '--ink-inverse',
  '--ink-dim',
  '--status-done',
  '--status-running',
  '--status-waiting',
  '--status-failed',
  '--status-idle',
  '--status-done-tint',
  '--status-running-tint',
  '--status-waiting-tint',
  '--status-failed-tint',
  '--status-idle-tint',
  '--shadow-overlay',
  '--backdrop',
]

test('every colour, shadow and backdrop token is declared in both theme scopes', async ({
  page,
}) => {
  // clause: TOKENS-3
  await page.goto('/')
  const missing = await page.evaluate(
    ({ names, scopes }) => {
      const rules = Array.from(document.styleSheets)
        .flatMap((sh) => Array.from((sh as CSSStyleSheet).cssRules ?? []))
        .filter((r): r is CSSStyleRule => r instanceof CSSStyleRule)
      const declaredIn = (sel: string) =>
        rules.filter((r) => r.selectorText === sel).flatMap((r) => Array.from(r.style))
      const root = declaredIn(scopes[0])
      const light = declaredIn(scopes[1])
      return names.filter((n) => !root.includes(n) || !light.includes(n))
    },
    { names: THEMED_TOKENS, scopes: THEME_SCOPES },
  )
  expect(missing).toEqual([])
})
