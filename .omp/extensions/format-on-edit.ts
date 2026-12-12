// Format each file oh-my-pi edits or writes to the repo standard.
// The standard lives in scripts/format_file.py (ruff + Prettier), shared with
// the Claude Code, Antigravity and opencode hooks. Best effort: never fails
// the tool call; commit-time pre-commit hooks are the gate.
import { spawnSync } from 'node:child_process'
import { join } from 'node:path'

// event.input carries `path` (write) and `path`/`paths` (edit, hashline form).
const EDIT_TOOLS = new Set(['edit', 'write', 'apply_patch', 'multiedit'])

function pathsOf(input: unknown): string[] {
  if (!input || typeof input !== 'object') return []
  const i = input as Record<string, unknown>
  const out: string[] = []
  for (const key of ['path', 'file_path', 'filePath']) {
    if (typeof i[key] === 'string' && i[key]) out.push(i[key] as string)
  }
  if (Array.isArray(i.paths)) {
    for (const p of i.paths) if (typeof p === 'string' && p) out.push(p)
  }
  return [...new Set(out)]
}

export default function formatOnEdit(pi: any) {
  pi.on('tool_result', async (event: any) => {
    if (event.isError || !EDIT_TOOLS.has(event.toolName)) return
    const paths = pathsOf(event.input)
    if (paths.length === 0) return
    const root = spawnSync('git', ['rev-parse', '--show-toplevel'], {
      encoding: 'utf8',
    }).stdout.trim()
    if (!root) return
    spawnSync('python3', [join(root, 'scripts/format_file.py'), ...paths], {
      cwd: process.cwd(),
      stdio: 'ignore',
      timeout: 60_000,
    })
  })
}
