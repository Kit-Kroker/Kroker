import { expect, test } from '@playwright/test'

// T1103: self-hosted IBM Plex faces and the theme base.
//
// CONSOLE-54: both shipped apps (the showcase and the MSW console) load all
// eight faces — two families x 400/500/600/700, 700 joining for v14 (D4) —
// from their own origin, and no
// request leaves localhost. The locally-installed guard: a machine that
// happens to have Plex installed satisfies fonts.check() without any web
// font, so the faces must also appear as FontFace entries with status
// "loaded" — only real @font-face declarations show up in document.fonts.
//
// CONSOLE-55: on the MSW console the base styles come from tokens — body
// background --ground-canvas, body font IBM Plex Sans, links in
// --ink-secondary — and keyboard focus shows an outline (NFR-P7-12).
// Assertions compare computed styles against each other; none of them
// names a hex colour or a pixel measurement.

const SHOWCASE = '/' // playwright baseURL, the showcase (4173)
const DASHBOARD = 'http://localhost:4175' // the MSW console
const APPS = [SHOWCASE, DASHBOARD]

const FAMILIES = ['IBM Plex Sans', 'IBM Plex Mono']
const WEIGHTS = ['400', '500', '600', '700']
const FACES = FAMILIES.flatMap((family) => WEIGHTS.map((weight) => ({ family, weight })))

function labelOf(url: string): string {
  return url === SHOWCASE ? 'showcase' : 'msw dashboard'
}

test('both apps load all eight self-hosted Plex faces', async ({ page }) => {
  // clause: CONSOLE-54
  const problems: string[] = []
  for (const url of APPS) {
    await page.goto(url)
    const faces = await page.evaluate(async (specs) => {
      const out: string[] = []
      // load() and check() also pass when the browser synthesizes a weight
      // from a nearby face (700 from 600), so the real proof of each face is
      // a FontFace entry for exactly this family and weight, status loaded.
      const synonym: Record<string, string> = { '400': 'normal', '700': 'bold' }
      for (const { family, weight } of specs) {
        const font = `${weight} 16px "${family}"`
        const loaded = await document.fonts.load(font, 'Kroker')
        if (loaded.length === 0) out.push(`${family} ${weight}: load() returned no faces`)
        if (!document.fonts.check(font)) out.push(`${family} ${weight}: check() is false`)
        const entries = Array.from(document.fonts).filter(
          (face) =>
            face.family.replace(/["']/g, '') === family &&
            face.status === 'loaded' &&
            [weight, synonym[weight]].includes(face.weight.replace(/["']/g, '')),
        )
        if (entries.length === 0) {
          out.push(`${family} ${weight}: no loaded FontFace entry for this weight`)
        }
      }
      return out
    }, FACES)
    problems.push(...faces.map((problem) => `${labelOf(url)}: ${problem}`))
  }
  expect(problems, 'faces that did not load from the app origin').toEqual([])
}) // clause: CONSOLE-54

test('no request leaves localhost in either app', async ({ page }) => {
  // clause: CONSOLE-54
  const external: string[] = []
  page.on('request', (request) => {
    const url = request.url()
    if (url.startsWith('data:') || url.startsWith('blob:') || url.startsWith('about:')) return
    const host = new URL(url).hostname
    if (host !== 'localhost' && host !== '127.0.0.1') external.push(url)
  })
  for (const url of APPS) {
    await page.goto(url, { waitUntil: 'load' })
    await page.evaluate(() => document.fonts.ready)
  }
  expect(external, 'requests that left localhost').toEqual([])
}) // clause: CONSOLE-54

test('the msw console base styles come from tokens', async ({ page }) => {
  // clause: CONSOLE-55
  await page.goto(DASHBOARD)
  await page.waitForSelector('a, button, input')
  await page.keyboard.press('Tab')
  const problems = await page.evaluate(() => {
    const out: string[] = []
    const resolved = (declaration: string, prop: 'color' | 'backgroundColor'): string => {
      const probe = document.createElement('div')
      probe.style.cssText = declaration
      document.body.appendChild(probe)
      const value = getComputedStyle(probe)[prop]
      probe.remove()
      return value
    }
    const body = getComputedStyle(document.body)
    if (!body.fontFamily.includes('IBM Plex Sans')) {
      out.push(`body font-family is ${body.fontFamily}`)
    }
    const canvas = resolved('background: var(--ground-canvas)', 'backgroundColor')
    if (body.backgroundColor !== canvas) {
      out.push(`body background ${body.backgroundColor} != --ground-canvas (${canvas})`)
    }
    // A bare anchor, not the page's first link: components style their own
    // links (HomeView's .panel-link is --ink-primary); only a bare <a>
    // exercises theme.css's link rule.
    const bare = document.createElement('a')
    bare.href = '#'
    document.body.appendChild(bare)
    const secondary = resolved('color: var(--ink-secondary)', 'color')
    const bareColour = getComputedStyle(bare).color
    bare.remove()
    if (bareColour !== secondary) {
      out.push(`bare link colour ${bareColour} != --ink-secondary (${secondary})`)
    }
    const active = document.activeElement
    if (!active || active === document.body) {
      out.push('keyboard Tab focused nothing')
    } else if (getComputedStyle(active).outlineStyle === 'none') {
      out.push(`${active.tagName} shows no outline on keyboard focus`)
    }
    return out
  })
  expect(problems, 'base-style gaps on the msw dashboard').toEqual([])
}) // clause: CONSOLE-55
