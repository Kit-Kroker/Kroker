"""``python scripts/contracts/gen_msw.py``: generate the dashboard's MSW files."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.contracts.codegen import main as _codegen_main
from scripts.contracts.codegen_msw import EXAMPLES_DIR, MSW_PLANES, generate_msw

__all__ = ["EXAMPLES_DIR", "MSW_PLANES", "generate_msw", "main"]


def main(argv: list[str] | None = None) -> int:
    """Run the `msw` step; `argv` is accepted for a CLI shape and ignored."""
    return _codegen_main(["msw"])


if __name__ == "__main__":
    raise SystemExit(main())
