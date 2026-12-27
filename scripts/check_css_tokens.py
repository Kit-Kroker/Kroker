"""The CSS token integrity gate (027 T1101).

A ``var(--x)`` naming no declaration is silently dropped by the browser, and
jsdom never resolves CSS, so unit tests cannot see it. This script scans the
.vue and .css files of the two UI source trees and reports every use that
resolves to nothing as ``path: --name``.

A use resolves when --x is declared in any tokens/tokens.css or app/theme.css
under the roots, is declared in the same file, is set by a quoted inline style
key (:style="{ '--x': n }"), or carries its own fallback.

Ratchet: scripts/css_tokens_baseline.txt lists the known undefined uses. A use
not listed fails, and a listed line that no longer occurs fails, so the file
only shrinks.

Runs as a step of scripts/check_ui.py and directly:
python scripts/check_css_tokens.py [root ...] [--write-baseline]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOTS = ("interfaces/ui/src", "interfaces/dashboard/frontend/src")
DEFAULT_BASELINE = REPO_ROOT / "scripts" / "css_tokens_baseline.txt"

SCANNED_SUFFIXES = frozenset({".vue", ".css"})
SKIPPED_SEGMENTS = frozenset({"node_modules", "dist"})
# The only files whose declarations are visible to other files.
GLOBAL_SOURCES = frozenset({("tokens", "tokens.css"), ("app", "theme.css")})

# The lookbehind keeps BEM selectors (.tab--active:hover) from declaring.
DECLARATION = re.compile(r"(?<![\w-])(--[\w-]+)\s*:")
INLINE_STYLE_KEY = re.compile(r"""['"](--[\w-]+)['"]\s*:""")
# The second group is "," when the var() carries a fallback.
VAR_USE = re.compile(r"var\(\s*(--[\w-]+)\s*([,)])")


def source_files(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.rglob("*")
        if path.suffix in SCANNED_SUFFIXES
        and path.is_file()
        and not SKIPPED_SEGMENTS.intersection(path.relative_to(root).parts)
    )


def undefined_uses(roots: list[Path], base: Path) -> set[str]:
    texts = {
        path: path.read_text(encoding="utf-8", errors="replace")
        for root in roots
        for path in source_files(root)
    }
    shared = {
        name
        for path, text in texts.items()
        if path.parts[-2:] in GLOBAL_SOURCES
        for name in DECLARATION.findall(text)
    }

    missing: set[str] = set()
    for path, text in texts.items():
        resolved = shared.union(DECLARATION.findall(text), INLINE_STYLE_KEY.findall(text))
        for name, delimiter in VAR_USE.findall(text):
            if delimiter != "," and name not in resolved:
                missing.add(f"{path.relative_to(base).as_posix()}: {name}")
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="*", default=DEFAULT_ROOTS, help="trees to scan")
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--base", type=Path, default=REPO_ROOT, help="report paths relative to")
    parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args(argv)

    roots = [REPO_ROOT / root for root in args.roots]
    absent = [root for root in roots if not root.is_dir()]
    if absent:
        for root in absent:
            print(f"no such root: {root.as_posix()}", file=sys.stderr)
        return 1

    found = undefined_uses(roots, args.base.resolve())

    if args.write_baseline:
        args.baseline.write_text(
            "".join(f"{line}\n" for line in sorted(found)), encoding="utf-8", newline="\n"
        )
        return 0

    known: set[str] = set()
    if args.baseline.is_file():
        known = set(args.baseline.read_text(encoding="utf-8").splitlines()) - {""}

    new, stale = sorted(found - known), sorted(known - found)
    for line in new:
        print(line)
    for line in stale:
        print(f"{line} (stale baseline line)")
    if new:
        print(f"undefined CSS tokens: {len(new)} use(s)", file=sys.stderr)
    if stale:
        print(f"delete {len(stale)} stale line(s) from {args.baseline.name}", file=sys.stderr)
    return 1 if new or stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
