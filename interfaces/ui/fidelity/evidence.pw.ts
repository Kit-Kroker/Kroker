import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// T1111: the evidence script (fidelity/evidence.ts, run by
// `npm run evidence -w @kroker/ui -- <screen> [dark|light]`), verified by
// spawning the real npm script as a user would. CI has no prototype file,
// so nothing here depends on one: the missing-prototype case uses a path
// that does not exist, and the never-renders case writes a lookalike html
// into the test's own output directory (testInfo.outputPath), never
// .workspace/tmp/fidelity — which the evidence script must not write to at
// all, enforced after every spawn by comparing the directory state.
// The runner is `vite-node fidelity/evidence.ts`; until the script exists
// every case below fails on its stderr assertion.

const HERE = dirname(fileURLToPath(import.meta.url))
const REPO = join(HERE, '../..', '..')
const TMP_FIDELITY = join(REPO, '.workspace', 'tmp', 'fidelity')

interface RunResult {
  code: number
  stdout: string
  stderr: string
}

function tmpFidelityState(): string {
  if (!existsSync(TMP_FIDELITY)) return '(absent)'
  const walk = (dir: string): string[] => {
    const out: string[] = []
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, entry.name)
      if (entry.isDirectory()) out.push(...walk(full))
      // the write time too: an overwritten file keeps its name
      else out.push(`${full} ${statSync(full).mtimeMs}`)
    }
    return out
  }
  return walk(TMP_FIDELITY).sort().join('\n')
}

async function runEvidence(
  args: string[],
  options: { prototypePath?: string } = {},
): Promise<RunResult> {
  const env = { ...process.env }
  if ('prototypePath' in options) env.KROKER_V14_PROTOTYPE = options.prototypePath
  else delete env.KROKER_V14_PROTOTYPE

  const before = tmpFidelityState()
  const child = spawn('npm', ['run', 'evidence', '-w', '@kroker/ui', '--', ...args], {
    cwd: REPO,
    env,
  })
  let stdout = ''
  let stderr = ''
  child.stdout.on('data', (chunk) => {
    stdout += String(chunk)
  })
  child.stderr.on('data', (chunk) => {
    stderr += String(chunk)
  })
  const killSwitch = setTimeout(() => child.kill('SIGKILL'), 120_000)
  const code: number = await new Promise((resolve) => {
    child.on('exit', (exitCode) => resolve(exitCode ?? -1))
  })
  clearTimeout(killSwitch)

  expect(tmpFidelityState(), 'evidence must not write files under .workspace/tmp/fidelity').toBe(
    before,
  )
  return { code, stdout, stderr }
}

test('a missing prototype file fails and names the path', async ({}, testInfo) => {
  const missing = testInfo.outputPath('no-such-prototype.html')
  const { code, stderr } = await runEvidence(['home'], { prototypePath: missing })
  expect(code, `exit code (stderr: ${stderr.slice(-400)})`).not.toBe(0)
  expect(stderr, 'stderr must name the missing prototype path').toContain(missing)
})

test('an unknown screen name fails and lists the known screens', async ({}, testInfo) => {
  const { code, stderr } = await runEvidence(['no-such-screen'], {
    prototypePath: testInfo.outputPath('unused.html'),
  })
  expect(code, `exit code (stderr: ${stderr.slice(-400)})`).not.toBe(0)
  for (const screen of ['home', 'inbox', 'work']) {
    expect(stderr, `stderr must list the known screen ${screen}`).toContain(screen)
  }
})

test('no screen argument fails with usage on stderr', async ({}, testInfo) => {
  const { code, stderr } = await runEvidence([], {
    prototypePath: testInfo.outputPath('unused.html'),
  })
  expect(code, `exit code (stderr: ${stderr.slice(-400)})`).not.toBe(0)
  expect(stderr, 'stderr must print usage').toMatch(/usage/i)
})

test('a theme argument other than dark or light fails', async ({}, testInfo) => {
  const { code, stderr } = await runEvidence(['home', 'sepia'], {
    prototypePath: testInfo.outputPath('unused.html'),
  })
  expect(code, `exit code (stderr: ${stderr.slice(-400)})`).not.toBe(0)
  // The theme must be named in the script's own voice — npm echoes the
  // invoked command line (with 'sepia' in it) on any failure, so ignore
  // lines that are just that echo.
  const named = stderr
    .split('\n')
    .filter((line) => line.includes('sepia') && !line.includes('vite-node fidelity/evidence.ts'))
  expect(named, 'stderr must name the rejected theme').not.toEqual([])
})

test('a prototype that never renders data-screen-label fails', async ({}, testInfo) => {
  mkdirSync(testInfo.outputPath(), { recursive: true })
  const lookalike = testInfo.outputPath('not-the-prototype.html')
  writeFileSync(
    lookalike,
    '<!doctype html><html><body><p>a file that is not the prototype</p></body></html>\n',
    'utf8',
  )
  const { code, stderr } = await runEvidence(['home'], { prototypePath: lookalike })
  expect(code, `exit code (stderr: ${stderr.slice(-400)})`).not.toBe(0)
  expect(stderr, 'stderr must say the prototype did not load').toMatch(/did not load/i)
})
