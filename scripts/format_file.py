"""Format one or more files to the repo standard; the agent post-edit hook.

Standard (the same tools pre-commit runs on commit):

* ``*.py``                          -- ``ruff check --fix`` then ``ruff format``,
  config in ``pyproject.toml``; ruff's ``extend-exclude`` is honoured.
  Unused imports/variables are left for the commit-time hook.
* ``interfaces/**``, ``api/**`` code -- Prettier (``.prettierrc.json``),
  ``.prettierignore`` honoured (generated clients stay untouched).

Two ways in:

    python scripts/format_file.py path [path ...]
    python scripts/format_file.py --hook      # JSON on stdin (Claude Code
                                              # PostToolUse: tool_input.file_path)

Best effort by design: a missing tool or a lint error ruff cannot fix is
reported on stderr and never fails the edit -- the commit-time hooks and CI
are the gate. Stdlib only (runs on the host python).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRETTIER_DIRS = ("interfaces/", "api/")
PRETTIER_SUFFIXES = frozenset(
    {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".css", ".html", ".json"}
)


def ruff_cmd() -> list[str] | None:
    venv_ruff = ROOT / ".venv" / "bin" / "ruff"
    if venv_ruff.exists():
        return [str(venv_ruff)]
    if shutil.which("ruff"):
        return ["ruff"]
    if shutil.which("uv"):
        return ["uv", "run", "--quiet", "--no-sync", "ruff"]
    return None


def prettier_cmd() -> list[str] | None:
    local = ROOT / "node_modules" / ".bin" / "prettier"
    if local.exists():
        return [str(local)]
    return None


def run(cmd: list[str]) -> None:
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    if out.returncode != 0:
        msg = (out.stderr or out.stdout).strip()
        if msg:
            print(f"format_file: {' '.join(cmd[:3])} ...: {msg}", file=sys.stderr)


def format_path(path: Path) -> None:
    try:
        rel = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return  # outside the repo
    if not path.is_file():
        return

    if path.suffix == ".py":
        ruff = ruff_cmd()
        if ruff is None:
            print("format_file: ruff not found; run `uv sync`", file=sys.stderr)
            return
        # F401/F841 stay unfixed here: mid-task an agent adds the import one
        # edit before the code that uses it. The commit-time ruff --fix
        # still removes what is really unused.
        unfixable = ["--unfixable", "F401", "--unfixable", "F841"]
        run([*ruff, "check", "--fix", "--exit-zero", *unfixable, "--force-exclude", "--quiet", rel])
        run([*ruff, "format", "--force-exclude", "--quiet", rel])
    elif path.suffix in PRETTIER_SUFFIXES and rel.startswith(PRETTIER_DIRS):
        prettier = prettier_cmd()
        if prettier is None:
            print("format_file: prettier not found; run `npm ci`", file=sys.stderr)
            return
        run([*prettier, "--write", "--log-level", "warn", rel])


def hook_paths() -> list[Path]:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return []
    tool_input = payload.get("tool_input") or {}
    file_path = tool_input.get("file_path") or tool_input.get("notebook_path")
    return [Path(file_path)] if file_path else []


def main(argv: list[str]) -> int:
    paths = hook_paths() if argv[:1] == ["--hook"] else [Path(a) for a in argv]
    for path in paths:
        format_path(path if path.is_absolute() else Path.cwd() / path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
