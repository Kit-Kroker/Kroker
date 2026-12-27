// The Artifacts screen's reads (v14 §6.1; FR-RD-001, FR-RD-002).

/** The contract's kind strings may carry runs of spaces ('Codebase   map'). */
export function kindLabel(kind: string): string {
  return kind.replace(/\s+/g, ' ').trim()
}

const GLYPHS: Record<string, string> = {
  Spec: '◇',
  Plan: '≡',
  Requirements: '?',
  'Codebase map': '⌗',
  'Pull request': '⇡',
  Report: '∿',
  'Research brief': '◎',
}

/** The kinds are an open set: one this build does not know reads a dot. */
export function kindGlyph(kind: string): string {
  return GLYPHS[kindLabel(kind)] ?? '·'
}

export function sizeLabel(body: string): string {
  const bytes = new TextEncoder().encode(body).length
  return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} kB`
}
