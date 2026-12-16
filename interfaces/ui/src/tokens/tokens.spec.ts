import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// Read as text, not via Vite's css pipeline: vitest's css filter empties
// ?raw imports, and this contract needs the declarations verbatim.
const tokensCss = readFileSync(join(__dirname, 'tokens.css'), 'utf8')

// T1102 (TOKENS-5): the v14 scale. Every literal the v14 canvas uses twice
// or more for type size, radius or weight — and every layout width three or
// more screens share — is a declared token, and numeric steps are named by
// their value. The steps are theme-invariant: declared on :root, with no
// light twin (they are not colours, so TOKENS-3 does not ask for one).
//
// This file pins the contract textually: each name must carry exactly the
// value below, on :root. The prototype canvas is never read here.
const V14_STEPS: Record<string, string> = {
  // Type sizes (px), named by their value.
  '--text-9': '9px',
  '--text-9-5': '9.5px',
  '--text-10': '10px',
  '--text-10-5': '10.5px',
  '--text-11-5': '11.5px',
  '--text-12-5': '12.5px',
  '--text-13-5': '13.5px',
  '--text-14': '14px',
  '--text-16': '16px',
  '--text-18': '18px',
  '--text-19': '19px',
  '--text-20': '20px',
  '--text-22': '22px',
  '--text-24': '24px',
  '--text-30': '30px',
  '--text-48': '48px',
  // Radii: ten px steps plus round.
  '--radius-1': '1px',
  '--radius-2': '2px',
  '--radius-3': '3px',
  '--radius-5': '5px',
  '--radius-6': '6px',
  '--radius-7': '7px',
  '--radius-9': '9px',
  '--radius-10': '10px',
  '--radius-14': '14px',
  '--radius-16': '16px',
  '--radius-round': '50%',
  // Font weights, unitless.
  '--weight-regular': '400',
  '--weight-medium': '500',
  '--weight-semibold': '600',
  '--weight-bold': '700',
  // Layout widths shared by three or more screens (px).
  '--width-460': '460px',
  '--width-560': '560px',
  '--width-900': '900px',
  '--width-980': '980px',
  '--width-1000': '1000px',
  '--width-1100': '1100px',
}

// The foundation steps already in the palette; the v14 work may add to the
// scale but never move these.
const EXISTING_STEPS: Record<string, string> = {
  '--text-xs': '11px',
  '--text-sm': '12px',
  '--text-md': '13px',
  '--text-lg': '15px',
  '--text-xl': '17px',
  '--radius-sm': '4px',
  '--radius-md': '8px',
  '--radius-lg': '12px',
}

/** The custom-property declarations of tokens.css's :root block. */
function rootDeclarations(css: string): Map<string, string> {
  const block = css.match(/:root\s*\{([^}]*)\}/)
  if (!block) throw new Error('tokens.css must declare a :root block')
  const declared = new Map<string, string>()
  for (const m of block[1].matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)) {
    declared.set(m[1], m[2].trim())
  }
  return declared
}

describe('token scale (tokens.css)', () => {
  it('declares every v14 step on :root with exactly its value', () => {
    const declared = rootDeclarations(tokensCss)
    const wrong = Object.entries(V14_STEPS).filter(([name, value]) => declared.get(name) !== value)
    expect(
      wrong.map(
        ([name, value]) => `${name}: want ${value}, got ${declared.get(name) ?? '<missing>'}`,
      ),
      'v14 steps missing from :root or carrying another value',
    ).toEqual([])
  }) // clause: TOKENS-5

  it('leaves the existing steps unchanged', () => {
    const declared = rootDeclarations(tokensCss)
    const wrong = Object.entries(EXISTING_STEPS).filter(
      ([name, value]) => declared.get(name) !== value,
    )
    expect(
      wrong.map(
        ([name, value]) => `${name}: want ${value}, got ${declared.get(name) ?? '<missing>'}`,
      ),
      'existing steps must keep their values',
    ).toEqual([])
  }) // clause: TOKENS-5
})
