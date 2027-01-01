"""P7 surface totals (CR-P3-02 §5, §7): operations, path items and examples of the three planes.

The counts are read from the documents themselves: each plane's root `openapi.yaml`, its path
items resolved by `$ref`, and every example file under `api/examples` except the scenario
exemptions file, which is not an example. A count the CR changes is pinned here, whole.
"""

from __future__ import annotations

from pathlib import Path

import yaml

API = Path(__file__).resolve().parents[2] / "api"
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
EXEMPTIONS_FILE = "scenario-exemptions.yaml"


def _load(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _resolve(root: Path, item: dict) -> dict:
    """The path item itself, or the one a `$ref` names in its file, by its JSON pointer."""
    if "$ref" not in item:
        return item
    file, _, pointer = item["$ref"].partition("#")
    node = _load((root.parent / file).resolve())
    for part in pointer.strip("/").split("/") if pointer else []:
        node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


def _plane(plane: str) -> tuple[int, int]:
    """(operations, path items) of one plane's root document."""
    root = API / plane / "openapi.yaml"
    paths = _load(root).get("paths", {})
    operations = 0
    for item in paths.values():
        node = _resolve(root, item)
        operations += sum(
            1
            for method, op in node.items()
            if method in METHODS and isinstance(op, dict) and "operationId" in op
        )
    return operations, len(paths)


def _examples() -> int:
    return sum(1 for path in (API / "examples").rglob("*.yaml") if path.name != EXEMPTIONS_FILE)


def test_the_ingest_plane_holds_fifteen_operations_and_fifteen_paths():
    assert _plane("ingest") == (15, 15)


def test_the_data_plane_holds_thirty_five_operations_and_thirty_three_paths():
    assert _plane("data-plane") == (35, 33)


def test_the_control_plane_is_unchanged_by_the_change():
    assert _plane("control-plane") == (141, 107)


def test_the_three_planes_hold_one_hundred_ninety_one_operations_and_155_paths():
    counts = [_plane(plane) for plane in ("ingest", "data-plane", "control-plane")]
    assert sum(operations for operations, _ in counts) == 191
    assert sum(paths for _, paths in counts) == 155


def test_the_examples_number_nine_hundred_fifty_nine():
    # Three arrived with portion 1's CRs: CR-P3-14 added the updateProject scope-missing
    # 403 example, CR-P3-15 one internal-error 500 example on each of the two artifact reads.
    assert _examples() == 962
