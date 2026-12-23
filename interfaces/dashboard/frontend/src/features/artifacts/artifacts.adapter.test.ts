import { describe, expect, it } from 'vitest'
import { kindGlyph, kindLabel, sizeLabel } from './artifacts.adapter'

// T1903 RED: the artifacts screen's reads (v14 §6.1; FR-RD-001, FR-X-018).
// Pure: the kind's label collapses whitespace runs; the glyph maps the open
// kind enum with a dot for anything else; the size reads the UTF-8 byte
// length of the body.

describe('kindLabel', () => {
  it('collapses runs of whitespace', () => {
    expect(kindLabel('Codebase   map')).toBe('Codebase map')
    expect(kindLabel('Pull request')).toBe('Pull request')
    expect(kindLabel('Spec')).toBe('Spec')
  })
})

describe('kindGlyph', () => {
  it('maps the known kinds', () => {
    expect(kindGlyph('Spec')).toBe('◇')
    expect(kindGlyph('Plan')).toBe('≡')
    expect(kindGlyph('Requirements')).toBe('?')
    expect(kindGlyph('Codebase   map')).toBe('⌗')
    expect(kindGlyph('Pull request')).toBe('⇡')
    expect(kindGlyph('Report')).toBe('∿')
    expect(kindGlyph('Research brief')).toBe('◎')
  })

  it('the enum is open: an unknown kind reads the dot', () => {
    expect(kindGlyph('Benchmark diff')).toBe('·')
    expect(kindGlyph('')).toBe('·')
  })
})

describe('sizeLabel', () => {
  it('reads the UTF-8 byte length under a kB as bytes', () => {
    expect(sizeLabel('hello')).toBe('5 B')
    expect(sizeLabel('héllo')).toBe('6 B') // é is two bytes in UTF-8
    expect(sizeLabel('')).toBe('0 B')
    expect(sizeLabel('a'.repeat(1023))).toBe('1023 B')
  })

  it('a kB and above reads one decimal over the 1024 base', () => {
    expect(sizeLabel('a'.repeat(1024))).toBe('1.0 kB')
    expect(sizeLabel('a'.repeat(1536))).toBe('1.5 kB')
    expect(sizeLabel('a'.repeat(1024 * 10))).toBe('10.0 kB')
  })
})
