// interfaces/ui/scripts/build-ds-bundle.spec.ts
import { describe, it, expect } from 'vitest'
import { readFileSync, existsSync, readdirSync } from 'node:fs'
import { dirname, join, resolve, sep } from 'node:path'

// 018 T049: stage_dots is deleted (the strip retired, S6); the bundle
// contract is retargeted to a surviving profile — status_pip's running
// state and its .cmp-status-pip class.
const f = 'dist-ds/status_pip/running.html'
const BUNDLE = 'dist-ds'

/** Every generated card html under dist-ds/, sorted. */
function cards(): string[] {
  const walk = (dir: string): string[] => {
    const out: string[] = []
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, e.name)
      if (e.isDirectory()) out.push(...walk(full))
      else if (e.name.endsWith('.html')) out.push(full)
    }
    return out
  }
  return walk(BUNDLE).sort()
}

// The bundle is a playwright snapshot: it exists only after
// `npm run build` (showcase) + `npm run ds:bundle` (headless chromium),
// both browser-dependent and gitignored. Same opt-in posture as the
// Python tiers' heavy markers — an absent bundle skips with a named
// reason instead of failing red on a fresh checkout.
// Card: .workspace/tasks/2026-11-15-ui-ds-bundle-test-order-coupling.md
describe.skipIf(!existsSync(f))('the ds bundle', () => {
  it('emits one file per profile', () => {
    expect(existsSync(f)).toBe(true)
  }) // clause: DS_BUNDLE-1

  it('puts the dsCard marker on the literal first line', () => {
    const first = readFileSync(f, 'utf8').split('\n')[0]
    expect(first).toMatch(/^<!-- @dsCard group="[^"]+" -->$/)
  }) // clause: DS_BUNDLE-2

  it('inlines the styles so a preview stands alone', () => {
    expect(readFileSync(f, 'utf8')).toContain('.cmp-status-pip')
  }) // clause: DS_BUNDLE-3

  // T1103b (DS_BUNDLE-4): the bundle is self-hosted. Cards name no Google
  // font host, reference no root-absolute /assets/ url (a preview opened
  // from dist-ds has no server root), and every font url() is a relative
  // path resolving to a file inside dist-ds (the shared _fonts/ folder),
  // with both families declaring 400/500/600/700.
  it('cards reference no Google font host', () => {
    const offenders = cards().filter((card) =>
      /fonts\.(googleapis|gstatic)\.com/.test(readFileSync(card, 'utf8')),
    )
    expect(offenders, 'cards still linking Google Fonts').toEqual([])
  }) // clause: DS_BUNDLE-4

  it('cards reference no root-absolute /assets/ url', () => {
    const offenders = cards().filter((card) =>
      /url\(\s*['"]?\/assets\//.test(readFileSync(card, 'utf8')),
    )
    expect(offenders, 'cards with root-absolute asset urls').toEqual([])
  }) // clause: DS_BUNDLE-4

  it('every font url() is relative and resolves inside the bundle', () => {
    const root = resolve(BUNDLE)
    const problems: string[] = []
    for (const card of cards()) {
      for (const face of readFileSync(card, 'utf8').matchAll(/@font-face\s*\{([^}]*)\}/g)) {
        for (const m of face[1].matchAll(/url\(\s*['"]?([^'")]+)['"]?\s*\)/g)) {
          const url = m[1].trim()
          if (/^(https?:)?\/\//.test(url) || url.startsWith('/')) {
            problems.push(`${card}: ${url} is not relative`)
            continue
          }
          const file = resolve(dirname(card), url)
          if (!file.startsWith(root + sep)) {
            problems.push(`${card}: ${url} resolves outside dist-ds`)
          } else if (!existsSync(file)) {
            problems.push(`${card}: ${url} does not exist in dist-ds`)
          }
        }
      }
    }
    expect(problems, 'font urls that are not bundle-relative files').toEqual([])
  }) // clause: DS_BUNDLE-4

  it('both families declare 400/500/600/700', () => {
    const weights: Record<string, string[]> = {}
    for (const card of cards()) {
      for (const face of readFileSync(card, 'utf8').matchAll(/@font-face\s*\{([^}]*)\}/g)) {
        const family = face[1].match(/font-family\s*:\s*['"]?([^'";]+)['"]?/)?.[1]?.trim()
        const weight = face[1].match(/font-weight\s*:\s*([^;}]+)/)?.[1]?.trim()
        if (family && weight) weights[family] = [...(weights[family] ?? []), weight]
      }
    }
    for (const family of ['IBM Plex Sans', 'IBM Plex Mono']) {
      const declared = [...new Set(weights[family] ?? [])].sort()
      const missing = ['400', '500', '600', '700'].filter((w) => !declared.includes(w))
      expect(
        missing,
        `${family} @font-face weights missing from the bundle (found ${declared})`,
      ).toEqual([])
    }
  }) // clause: DS_BUNDLE-4
})
