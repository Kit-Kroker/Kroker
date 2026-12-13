import type { DiffLine } from '@kroker/ui'

/** Convert a unified diff string into `@kroker/ui` `DiffLine[]` entries. */
export function parseUnifiedDiff(diff: string | null): DiffLine[] {
  if (!diff) return []
  const lines: DiffLine[] = []
  for (const raw of diff.split('\n')) {
    if (raw.startsWith('@@') || raw.startsWith('---') || raw.startsWith('+++')) {
      continue
    }
    if (raw.startsWith('+')) {
      lines.push({ kind: 'add', text: raw.slice(1) })
    } else if (raw.startsWith('-')) {
      lines.push({ kind: 'remove', text: raw.slice(1) })
    } else {
      lines.push({ kind: 'context', text: raw.startsWith(' ') ? raw.slice(1) : raw })
    }
  }
  return lines
}
