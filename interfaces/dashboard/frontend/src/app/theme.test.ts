/** T1103 (CONSOLE-55 / CONSOLE-54): the theme base, pinned textually.
 *
 * theme.css is the shell's base stylesheet: the scrollbar rides tokens, the
 * canvas keyframes replace fc-pulse, controls inherit the document font,
 * and no pass-two alias (--ground-1, --link) survives in it. Both index
 * html files must link no Google font host — the faces are self-hosted
 * (CONSOLE-54). RED: theme.css still carries fc-pulse and both aliases,
 * has no control font rule, and the dashboard index.html still links
 * fonts.googleapis.com.
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

const FRONTEND = join(__dirname, '../..')
const INTERFACES = join(__dirname, '../../../..')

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

describe('theme.css base (T1103)', () => {
  it('styles the scrollbar from tokens: 10px width, thumb --line-strong at --radius-5, no border', () => {
    const ruleOf = (selector: string) => rules(themeCss).find((rule) => rule.selector === selector)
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

    const dash = keyframesSlice(themeCss, 'k5-dash')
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

    const pulse = keyframesSlice(themeCss, 'k5-pulse')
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

    expect(themeCss, 'fc-pulse must be gone from theme.css').not.toContain('fc-pulse')
    expect(problems, 'keyframes are not the v14 set').toEqual([])
  }) // clause: CONSOLE-55

  it('button, input and textarea inherit the document font', () => {
    const problems: string[] = []
    for (const tag of ['button', 'input', 'textarea']) {
      const controls = rules(themeCss).filter((rule) =>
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
    expect(themeCss).not.toMatch(/--ground-1\b/)
    expect(themeCss).not.toMatch(/--link\b/)
  }) // clause: CONSOLE-55

  it('index.html links no Google font host in either app', () => {
    const offenders = htmlFiles
      .filter(([, html]) => /fonts\.(googleapis|gstatic)\.com/.test(html))
      .map(([name]) => name)
    expect(offenders, 'files still linking Google Fonts').toEqual([])
  }) // clause: CONSOLE-54
})
