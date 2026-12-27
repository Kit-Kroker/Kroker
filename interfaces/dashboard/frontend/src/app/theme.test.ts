/** T1103/T1109 (CONSOLE-55 / CONSOLE-54): the theme base, pinned textually.
 *
 * The base stylesheet is shared by the console and the showcase: it lives in
 * ui/src/tokens/base.css, and dashboard app/theme.css only imports it
 * ('@kroker/ui/tokens/base.css'). base.css carries the scrollbar (which
 * rides tokens), the v14 keyframes (fc-pulse is gone), controls that
 * inherit the document font, and no pass-two alias (--ground-1, --link).
 * Neither file may link a Google font host — the faces are self-hosted
 * (CONSOLE-54). RED: base.css does not exist yet and theme.css still holds
 * the base itself.
 */
import { describe, expect, it } from 'vitest'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const FRONTEND = join(__dirname, '../..')
const INTERFACES = join(__dirname, '../../../..')
const BASE = join(INTERFACES, 'ui', 'src', 'tokens', 'base.css')

// The shared base stylesheet (T1109). Read only when present so a missing
// file is the named assertion below instead of a suite-load ENOENT.
const baseExists = existsSync(BASE)
const baseCss = baseExists ? readFileSync(BASE, 'utf8') : ''
const themeCss = readFileSync(join(__dirname, 'theme.css'), 'utf8')
const htmlFiles: [string, string][] = [
  ['dashboard index.html', readFileSync(join(FRONTEND, 'index.html'), 'utf8')],
  ['showcase index.html', readFileSync(join(INTERFACES, 'ui', 'showcase', 'index.html'), 'utf8')],
]

type Rule = { selector: string; body: string }

/** Top-level `selector { body }` rules; nested blocks (@keyframes frames) are
 * not modelled here — keyframes are asserted on their raw slice instead. */
function rules(css: string): Rule[] {
  const out: Rule[] = []
  for (const m of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    out.push({ selector: m[1].trim(), body: m[2] })
  }
  return out
}

function declarations(body: string): Map<string, string> {
  const map = new Map<string, string>()
  for (const m of body.matchAll(/([-a-z]+)\s*:\s*([^;}]+)/g)) {
    map.set(m[1].trim(), m[2].trim())
  }
  return map
}

/** Either longhand or shorthand, since both are legitimate CSS. */
function declared(
  map: Map<string, string>,
  shorthand: string,
  longhand: string,
): string | undefined {
  return map.get(shorthand) ?? map.get(longhand)
}

/** The raw slice from one @keyframes rule to the next (or EOF). */
function keyframesSlice(css: string, name: string): string {
  const at = css.indexOf(`@keyframes ${name}`)
  if (at === -1) return ''
  const next = css.indexOf('@keyframes', at + 1)
  return css.slice(at, next === -1 ? css.length : next)
}

describe('the shared theme base (T1103/T1109)', () => {
  it('exists at ui/src/tokens/base.css, shared by console and showcase', () => {
    expect(baseExists, 'missing ui/src/tokens/base.css — the base styles move there (T1109)').toBe(
      true,
    )
  }) // clause: CONSOLE-55

  it('dashboard theme.css is an @import of the shared base', () => {
    expect(themeCss).toMatch(/@import\s+['"]@kroker\/ui\/tokens\/base\.css['"]/)
  }) // clause: CONSOLE-55

  it('styles the scrollbar from tokens: 10px width, thumb --line-strong at --radius-5, no border', () => {
    const ruleOf = (selector: string) => rules(baseCss).find((rule) => rule.selector === selector)
    const problems: string[] = []

    const bar = ruleOf('::-webkit-scrollbar')
    const barDecls = bar ? declarations(bar.body) : new Map()
    if (barDecls.get('width') !== '10px') {
      problems.push(`::-webkit-scrollbar width is ${barDecls.get('width') ?? 'unset'}, want 10px`)
    }

    const thumb = ruleOf('::-webkit-scrollbar-thumb')
    const thumbDecls = thumb ? declarations(thumb.body) : new Map()
    if (declared(thumbDecls, 'background', 'background-color') !== 'var(--line-strong)') {
      problems.push('::-webkit-scrollbar-thumb background must be var(--line-strong)')
    }
    if (thumbDecls.get('border-radius') !== 'var(--radius-5)') {
      problems.push(
        `::-webkit-scrollbar-thumb border-radius is ${thumbDecls.get('border-radius') ?? 'unset'}, want var(--radius-5)`,
      )
    }
    if (thumbDecls.has('border')) {
      problems.push('::-webkit-scrollbar-thumb must not declare a border')
    }

    const track = ruleOf('::-webkit-scrollbar-track')
    const trackDecls = track ? declarations(track.body) : new Map()
    if (declared(trackDecls, 'background', 'background-color') !== 'transparent') {
      problems.push('::-webkit-scrollbar-track background must be transparent')
    }

    expect(problems, 'scrollbar base is not from tokens').toEqual([])
  }) // clause: CONSOLE-55

  it('replaces fc-pulse with the k5-dash and k5-pulse keyframes', () => {
    const problems: string[] = []

    const dash = keyframesSlice(baseCss, 'k5-dash')
    if (!dash) {
      problems.push('no @keyframes k5-dash')
    } else {
      const offsets = [...dash.matchAll(/stroke-dashoffset\s*:\s*(-?[\d.]+)/g)].map((m) =>
        parseFloat(m[1]),
      )
      if (!offsets.includes(-26)) {
        problems.push(`k5-dash never reaches stroke-dashoffset -26 (found ${offsets})`)
      }
    }

    const pulse = keyframesSlice(baseCss, 'k5-pulse')
    if (!pulse) {
      problems.push('no @keyframes k5-pulse')
    } else {
      const opacities = [...pulse.matchAll(/opacity\s*:\s*([\d.]+)/g)].map((m) => parseFloat(m[1]))
      for (const wanted of [1, 0.35]) {
        if (!opacities.includes(wanted)) {
          problems.push(`k5-pulse never sets opacity ${wanted} (found ${opacities})`)
        }
      }
      for (const frame of ['0%', '100%', '50%']) {
        if (!pulse.includes(frame)) problems.push(`k5-pulse has no ${frame} frame`)
      }
    }

    expect(baseCss, 'fc-pulse must be gone from base.css').not.toContain('fc-pulse')
    expect(themeCss, 'fc-pulse must be gone from theme.css').not.toContain('fc-pulse')
    expect(problems, 'keyframes are not the v14 set').toEqual([])
  }) // clause: CONSOLE-55

  it('button, input and textarea inherit the document font', () => {
    const problems: string[] = []
    for (const tag of ['button', 'input', 'textarea']) {
      const controls = rules(baseCss).filter((rule) =>
        new RegExp(`(?:^|[\\s,])${tag}(?=[\\s,{]|$)`).test(rule.selector),
      )
      const inherits = controls.some(
        (rule) => declarations(rule.body).get('font-family') === 'inherit',
      )
      if (!inherits) problems.push(`no rule gives ${tag} font-family: inherit`)
    }
    expect(problems, 'controls must inherit the document font').toEqual([])
  }) // clause: CONSOLE-55

  it('names no pass-two alias', () => {
    expect(baseCss, 'base.css must name no pass-two alias').not.toMatch(/--ground-1\b/)
    expect(baseCss, 'base.css must name no pass-two alias').not.toMatch(/--link\b/)
    expect(themeCss, 'theme.css must name no pass-two alias').not.toMatch(/--ground-1\b/)
    expect(themeCss, 'theme.css must name no pass-two alias').not.toMatch(/--link\b/)
  }) // clause: CONSOLE-55

  it('index.html links no Google font host in either app', () => {
    const offenders = htmlFiles
      .filter(([, html]) => /fonts\.(googleapis|gstatic)\.com/.test(html))
      .map(([name]) => name)
    expect(offenders, 'files still linking Google Fonts').toEqual([])
  }) // clause: CONSOLE-54
})
