// Test harness: lint one mini-document with exactly the rules under test.
//
// Runs the real Redocly CLI in a child process (no shell) against a temporary
// config that lists only the Kroker plugin and the given rules -- no `extends`,
// so nothing but the rule under test is enabled. Never throws for a lint
// result: a CLI failure to load its config or plugin comes back as exitCode 2
// with the CLI's stderr, so the calling test can fail with that message.

import { execFile } from 'node:child_process';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const pluginPath = join(here, '..', 'plugins', 'kroker.js');

const require = createRequire(import.meta.url);
const cliPackagePath = require.resolve('@redocly/cli/package.json');
const cliEntry = join(dirname(cliPackagePath), require(cliPackagePath).bin.redocly);

function run(args, options) {
  return new Promise((resolve, reject) => {
    execFile(process.execPath, args, options, (error, stdout, stderr) => {
      if (error && typeof error.code !== 'number') {
        reject(error); // the process could not start at all: a harness bug
        return;
      }
      resolve({ exitCode: error ? error.code : 0, stdout, stderr });
    });
  });
}

export async function lintFixture({ fixture, rules }) {
  const dir = await mkdtemp(join(tmpdir(), 'kroker-lint-'));
  try {
    // Redocly only accepts a config named like redocly.yaml in the run directory.
    const config = join(dir, 'redocly.yaml');
    await writeFile(
      config,
      JSON.stringify({ plugins: [pluginPath], rules }, null, 2),
      'utf8',
    );
    const { exitCode, stdout, stderr } = await run(
      [cliEntry, 'lint', fixture, '--config', config, '--format', 'json'],
      { cwd: dir, env: { ...process.env, REDOCLY_TELEMETRY: 'off' }, maxBuffer: 16 * 1024 * 1024 },
    );

    let report = {};
    try {
      report = JSON.parse(stdout);
    } catch {
      // Not JSON: the CLI failed before linting (exit 2). stderr says why.
    }
    return {
      exitCode,
      stderr,
      stdout,
      totals: report.totals ?? { errors: 0, warnings: 0 },
      problems: report.problems ?? [],
    };
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
}
