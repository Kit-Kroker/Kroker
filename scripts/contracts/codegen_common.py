"""Shared helpers of the contract generators.

The step modules import these; ``scripts.contracts.codegen`` re-exports them so
the public module keeps the names the tests and the scripts already use.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "api"

TIMEOUT_SECONDS = 120


class CodegenError(RuntimeError):
    """The package could not be generated (bad contract, generator failure)."""


def sync(source: Path, target: Path) -> tuple[list[Path], list[Path]]:
    """Make `target` hold exactly the files of `source`, byte for byte.

    Returns the relative paths written (new or changed) and the relative
    paths removed (in `target`, not in `source`). `__pycache__` is left alone.
    """
    source, target = Path(source), Path(target)
    files = sorted(path for path in source.rglob("*") if path.is_file())
    names = {path.relative_to(source) for path in files}
    written = []
    for path in files:
        relative = path.relative_to(source)
        destination = target / relative
        data = path.read_bytes()
        if not destination.is_file() or destination.read_bytes() != data:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            written.append(relative)
    removed = []
    for path in sorted(target.rglob("*"), reverse=True):  # a missing target holds nothing
        if "__pycache__" in path.parts:
            continue
        if path.is_file() and path.relative_to(target) not in names:
            path.unlink()
            removed.append(path.relative_to(target))
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    return written, removed


@cache
def _mapping(file: Path) -> dict[str, Any]:
    """What a YAML file holds, as a mapping; shared by every reader of the file."""
    try:
        content = yaml.safe_load(file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        raise CodegenError(f"{file}: cannot be read as YAML: {reason}") from error
    if not isinstance(content, Mapping):
        raise CodegenError(f"{file}: not a mapping")
    if not all(isinstance(key, str) for key in content):
        raise CodegenError(f"{file}: holds a key that is not a string")
    return dict(content)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _ts_string(text: str) -> str:
    """`text` as a single-quoted TypeScript string literal."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _mirror(source: Path, target: Path) -> bool:
    """Make `target` hold the bytes of `source`; whether it had to be written."""
    data = Path(source).read_bytes()
    if target.is_file() and target.read_bytes() == data:
        return False
    _write(target, data.decode("utf-8"))
    return True
