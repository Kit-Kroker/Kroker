"""Bundle Kroker's multi-file contract documents into one file per plane.

`redocly bundle` resolves every external `$ref`: a path item's content is
inlined where it is referenced, everything else is collected under
`components`, and the remaining refs are rewritten to internal `#/`
pointers — so a bundle is one self-contained document. This is step 3 of
the contracts check (R-09): lint, then bundle into `build/contracts/`
(gitignored; a build artifact, never committed), then validate examples
and the rest against the bundle.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REDOCLY_CLI = REPO_ROOT / "node_modules" / "@redocly" / "cli" / "bin" / "cli.js"
TIMEOUT_SECONDS = 120

PLANES = ("control-plane", "data-plane", "ingest")


class BundleError(RuntimeError):
    """The bundler could not produce an output (bad input, CLI failure)."""


def root_for(plane: str) -> Path:
    """The contract root document of a plane."""
    return REPO_ROOT / "api" / plane / "openapi.yaml"


def output_for(plane: str) -> Path:
    """Where a plane's bundle lands: build/contracts/<plane>.yaml."""
    return REPO_ROOT / "build" / "contracts" / f"{plane}.yaml"


def bundle(root: Path, output: Path) -> Path:
    """Bundle the document at `root` into `output`; returns `output`.

    Any existing output is removed before the run, so a failed bundle
    never leaves a stale artifact that a later step could mistake for a
    fresh one. A non-zero CLI exit, a missing `node`, or a timeout raise
    :class:`BundleError` carrying the CLI's complaint.
    """
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    command = ["node", str(REDOCLY_CLI), "bundle", str(Path(root)), "-o", str(output)]
    try:
        result = subprocess.run(
            command,
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            env={**os.environ, "REDOCLY_TELEMETRY": "off"},
        )
    except subprocess.TimeoutExpired as error:
        raise BundleError(f"redocly bundle timed out after {TIMEOUT_SECONDS}s: {root}") from error
    except OSError as error:
        raise BundleError(f"could not run redocly bundle ({command[0]}): {error}") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise BundleError(f"redocly bundle failed for {root}:\n{detail}")
    return output


def main(argv: list[str] | None = None) -> int:
    """Bundle the given planes (all three by default); 0 on success."""
    planes = list(argv) if argv else list(PLANES)
    status = 0
    for plane in planes:
        root, output = root_for(plane), output_for(plane)
        print(f"bundling {plane}: {root} -> {output}")
        try:
            bundle(root, output)
        except BundleError as error:
            print(error, file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
