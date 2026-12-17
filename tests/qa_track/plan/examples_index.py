"""Q104: the example index — which scenarios the frozen contract exemplifies, and how.

Reads every `x-kroker-scenario` of `api/examples/**` and builds, per scenario, its operations:
`{plane, operationId, method, path, case}` — the plane from the directory, the operationId and the
case from the file name (`<operationId>.<case>.yaml`), the method and the path template from that
plane's OpenAPI document (its `$ref` path items are followed; templates stay server-relative).

`main --check` exits 0 when `qa/e2e/fixtures/scenarios.generated.json` matches the examples and 1
on drift (or when the file is absent); without `--check` it (re)writes the file. The generated
fixture is what a Playwright `useScenario` steers with (Q301): the `x-kroker-example` header needs
the operation and the case, and the MSW handler the method and the path.

tasks-qa.md Q104: at `api-v1.0.0` 124 of the spec's 162 scenarios are exemplified; every one of
the 38 that are not has an exemption in `api/examples/scenario-exemptions.yaml`, or a map target
other than `msw`, or is in `OK_ONLY` — the screen scenarios that run on the `ok` cases.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

try:
    from yaml import CSafeLoader as _YamlLoader
except ImportError:  # libyaml is optional; the pure-Python loader is correct, only slower
    from yaml import SafeLoader as _YamlLoader


def _load(path: Path) -> Any:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_YamlLoader)


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = ROOT / "qa" / "e2e" / "fixtures" / "scenarios.generated.json"
EXEMPTIONS = "scenario-exemptions.yaml"

PLANES = ("control-plane", "data-plane", "ingest")
METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "trace"})

# The screen scenarios that run on the `ok` cases (tasks-qa.md Q104; the task's text names nine).
OK_ONLY = frozenset(
    {
        "AS-SH-01",
        "AS-SH-02",
        "AS-SH-03",
        "AS-HOME-02",
        "AS-FAC-07",
        "AS-FAC-08",
        "AS-SWM-03",
        "AS-SWM-05",
        "AS-SWM-08",
    }
)


def _plane_operations(root: Path, plane: str) -> dict[str, tuple[str, str]]:
    """operationId -> (METHOD, path template) for one plane, its `$ref` path items followed —
    each $ref'd file parsed once, however many path entries point into it."""
    document_path = root / "api" / plane / "openapi.yaml"
    document = _load(document_path)
    operations: dict[str, tuple[str, str]] = {}
    ref_files: dict[Path, Any] = {}
    for template, item in (document.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        ref = item.get("$ref")
        if ref:
            file_part, _, pointer = ref.partition("#")
            target_path = (document_path.parent / file_part).resolve()
            if target_path not in ref_files:
                ref_files[target_path] = _load(target_path)
            resolved: Any = ref_files[target_path]
            for segment in (segment for segment in pointer.split("/") if segment):
                resolved = resolved[segment.replace("~1", "/").replace("~0", "~")]
            item = resolved
        for method, operation in item.items():
            if method.lower() in METHODS and isinstance(operation, dict):
                operation_id = operation.get("operationId")
                if operation_id:
                    operations[operation_id] = (method.upper(), template)
    return operations


def build(root: Path = ROOT) -> dict[str, list[dict[str, str]]]:
    """The scenario -> operations index of the examples under `root`'s `api/examples`."""
    root = Path(root)
    operations = {plane: _plane_operations(root, plane) for plane in PLANES}
    index: dict[str, list[dict[str, str]]] = {}
    for file in sorted((root / "api" / "examples").rglob("*.yaml")):
        if file.name == EXEMPTIONS:
            continue
        relative = file.relative_to(root / "api" / "examples")
        plane = relative.parts[0] if len(relative.parts) > 1 else ""
        if plane not in operations:
            continue
        document = _load(file)
        scenario = document.get("x-kroker-scenario") if isinstance(document, dict) else None
        if not scenario or not isinstance(scenario, str):
            continue
        operation_id, _, case = file.stem.partition(".")
        if operation_id not in operations[plane]:
            raise ValueError(
                f"{file.relative_to(root)}: no operation {operation_id!r} in the {plane} document"
            )
        method, template = operations[plane][operation_id]
        index.setdefault(scenario, []).append(
            {
                "plane": plane,
                "operationId": operation_id,
                "method": method,
                "path": template,
                "case": case,
            }
        )
    for entries in index.values():
        entries.sort(key=lambda entry: (entry["plane"], entry["operationId"], entry["case"]))
    return dict(sorted(index.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tests.qa_track.plan.examples_index",
        description="Write (or check) the per-scenario index of the contract's examples (Q104).",
    )
    parser.add_argument("--check", action="store_true", help="compare the file instead of writing")
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository root")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="the generated JSON file")
    args = parser.parse_args(argv)
    built = build(args.root)
    if not args.check:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(built, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return 0
    if not args.out.is_file():
        print(f"{args.out}: the generated index is absent; regenerate it (drop --check)")
        return 1
    on_disk = json.loads(args.out.read_text(encoding="utf-8"))
    if on_disk != built:
        print(f"{args.out}: drifted from the examples under {args.root / 'api' / 'examples'}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
