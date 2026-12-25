import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, sep } from 'node:path'

// T2202 (b): the primitives source guard, beside boundaries.test.ts. The
// v14 §0/§14 contracts reserve <h1> for the four screens that own a real
// page greeting, reserve role="switch" for the builder's bordered control,
// and route every loading line through StateNote. This guard reads the
// features templates directly, so a violation is named by file.

const FEATURES = join(__dirname, '..', 'features')

function walk(dir: string): string[] {
  const out: string[] = []
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry)
    if (statSync(full).isDirectory()) out.push(...walk(full))
    else if (entry.endsWith('.vue')) out.push(full)
  }
  return out
}

const FILES = walk(FEATURES)
const key = (full: string) => relative(FEATURES, full).split(sep).join('/')

const H1_ALLOWED = new Set([
  'home/HomeView.vue',
  'chat/ChatHeader.vue',
  'chat/ChatView.vue',
  'run/swarm/SwarmHeader.vue',
])

describe('primitives source guard (T2202)', () => {
  it('no feature template renders its own <h1> outside the four page greetings', () => {
    const offenders = FILES.filter((f) => !H1_ALLOWED.has(key(f))).filter((f) =>
      readFileSync(f, 'utf8').match(/<h1[\s>]/),
    )
    expect(
      offenders.map(key),
      'screens must render their title through PageHeader, not their own h1',
    ).toEqual([])
  })

  it('no role="switch" outside the builder configure panel', () => {
    const offenders = FILES.filter((f) => key(f) !== 'factory/BuilderConfigure.vue').filter((f) =>
      readFileSync(f, 'utf8').includes('role="switch"'),
    )
    expect(
      offenders.map(key),
      'switches use the ToggleSwitch primitive; only the builder keeps its own bordered control',
    ).toEqual([])
  })

  it('no template hardcodes the loading line outside StateNote', () => {
    const offenders = FILES.filter((f) => {
      const source = readFileSync(f, 'utf8')
      const template = source.slice(source.indexOf('<template>'), source.lastIndexOf('</template>'))
      const outside = template.replace(/<StateNote\b[\s\S]*?<\/StateNote>/g, '')
      return /\b[Ll]oading\b[^<>{}="']*…/.test(outside)
    })
    expect(
      offenders.map(key),
      'loading lines render through StateNote, not a hand-written sentence',
    ).toEqual([])
  })
})
