"""CR-P3-15: the artifact chips are spelled as FR-RD-001 says, the status lines name the
third form, and the artifact reads declare the 500 they can answer (happy rows).

The change (signed 2026-12-31, option A) edits `api/data-plane` in three places:
1. the kind enum spells the chip `Codebase map` with ONE space (it was three), in the two schemas
   `components/schemas/artifacts/Artifact.yaml` and `ArtifactSummary.yaml`, and in the kind query
   of `paths/artifacts.yaml`;
2. the status description of both schemas names a third form, `published · ‹time›`, beside the two
   of AS-RD-01 (`approved by ‹name› · ‹time›`, `auto-approved · SOFT ‹score›`);
3. `artifacts_getArtifact` and `artifacts_getArtifactContent` declare a 500
   (application/problem+json) whose schema is the new
   `components/schemas/artifacts/Problem500InternalError.yaml`, with an example
   `internal-error-500` in each operation's examples, whose detail is the gateway's own answer:
   "The artifact could not be read." (`src/kroker_gateway/artifacts.py`).

Rows:
- test_cr15_01: the one-space enum in the three places, and the three-space spelling nowhere under
  `api/data-plane`;
- test_cr15_02: both status descriptions name the third form and still cite AS-RD-01;
- test_cr15_03 and test_cr15_04: each read declares its 500, whose schema and example conform;
- test_cr15_05: the generated Python binding accepts `Codebase map` and refuses `Codebase   map`.

Every check takes a `root` (default: this checkout), so qa-chaos can run the same check against a
copy of the tree in which a row is mutated. Nothing here imports the services: the binding row runs
in a child interpreter with `PYTHONPATH` set to that root's `src`.

Written RED first: on the pre-change tree all five rows failed (the three-space spelling was
still there, the status descriptions named two forms, the 500s were undeclared and the binding
still held the three-space value). On the applied tree every row passes.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from tests.conftest import child_env

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path("api/data-plane")
PATHS_FILE = Path("api/data-plane/paths/artifacts.yaml")
SCHEMAS = Path("api/data-plane/components/schemas/artifacts")
EXAMPLES_DIR = Path("api/examples/data-plane/artifacts")
CORE = Path("api/control-plane/components/schemas/core/core.yaml")
SRC = Path("src")
BINDING = Path("src/kroker_api/data_plane/artifacts.py")

ONE_SPACE = "Codebase map"
THREE_SPACES = "Codebase   map"
KINDS = ["Spec", "Plan", "Requirements", ONE_SPACE, "Pull request", "Research brief", "Report"]
QUERY_KINDS = ["All", *KINDS]
STATUS_FORMS = (
    "approved by ‹name› · ‹time›",
    "auto-approved · SOFT ‹score›",
    "published · ‹time›",
)
CITED = "AS-RD-01"
PROBLEM_NAME = "Problem500InternalError"
INTERNAL_DETAIL = "The artifact could not be read."
NEW_PROBLEM = "Problem500InternalError.yaml"
CASE = "internal-error-500"
TIMEOUT = 180


def _load(path: Path) -> Any:
    """The YAML document at `path`, by yaml.safe_load; None when the file is absent."""
    if not path.is_file():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _rel(root: Path, path: Path) -> str:
    """A path from `root` when it lies there, else as given."""
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def _resolve(ref: str, base: Path) -> tuple[Any, Path] | None:
    """The node a local `$ref` names and the file it lives in; None when it names nothing."""
    name, _, pointer = ref.partition("#")
    file = (base.parent / name).resolve() if name else base
    node = _load(file)
    for part in [item for item in pointer.split("/") if item]:
        key = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node, file


def _inline(node: Any, base: Path, hops: int = 0) -> Any:
    """`node` with every `$ref` replaced by its target, at any depth; an unresolved one stays."""
    if hops > 50:
        return node
    if isinstance(node, list):
        return [_inline(item, base, hops) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" not in node:
        return {key: _inline(value, base, hops) for key, value in node.items()}
    found = _resolve(node["$ref"], base) if isinstance(node["$ref"], str) else None
    if found is None:
        return node
    target, file = found
    resolved = _inline(target, file, hops + 1)
    siblings = {k: _inline(v, base, hops + 1) for k, v in node.items() if k != "$ref"}
    return {**resolved, **siblings} if isinstance(resolved, dict) else resolved


def enum_values(root: Path = ROOT) -> dict[str, list[Any] | None]:
    """The kind enum in each of the three places: the two schemas and the paths' kind query."""
    values: dict[str, list[Any] | None] = {}
    for name in ("Artifact", "ArtifactSummary"):
        document = _load(root / SCHEMAS / f"{name}.yaml") or {}
        kind = (document.get(name) or {}).get("properties", {}).get("kind", {})
        values[name] = kind.get("enum") if isinstance(kind, dict) else None
    operation = _operation(root, "artifacts_listArtifacts")
    query = None
    for parameter in (operation or {}).get("parameters", []):
        if isinstance(parameter, dict) and parameter.get("name") == "kind":
            schema = parameter.get("schema")
            query = schema.get("enum") if isinstance(schema, dict) else None
    values["paths kind query"] = query
    return values


def three_space_hits(root: Path = ROOT) -> list[str]:
    """Every line under api/data-plane that spells the chip with three spaces, as `file:line`."""
    hits: list[str] = []
    for file in sorted((root / DATA_DIR).rglob("*")):
        if not file.is_file():
            continue
        text = file.read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), start=1):
            if THREE_SPACES in line:
                hits.append(f"{_rel(root, file)}:{number}")
    return hits


def _operation(root: Path, operation_id: str) -> dict[str, Any] | None:
    """The operation with `operationId` in the artifacts path file; None when it is not there."""
    paths = _load(root / PATHS_FILE) or {}
    for item in paths.values():
        if not isinstance(item, dict):
            continue
        for method, operation in item.items():
            if method in ("get", "post", "put", "patch", "delete") and isinstance(operation, dict):
                if operation.get("operationId") == operation_id:
                    return operation
    return None


def status_description(root: Path = ROOT, name: str = "Artifact") -> str | None:
    """The `status` property's description of the schema `name`; None when it is not there."""
    document = _load(root / SCHEMAS / f"{name}.yaml") or {}
    status = (document.get(name) or {}).get("properties", {}).get("status", {})
    text = status.get("description") if isinstance(status, dict) else None
    return text if isinstance(text, str) else None


def binding_verdicts(root: Path, kinds: list[str], body: dict[str, Any]) -> dict[str, bool]:
    """For each kind: whether ArtifactSummary accepts `body` with that kind, under root's generated
    binding, in a child interpreter whose path is root's `src`. Nothing is imported here."""
    code = (
        "import json, sys\n"
        "from kroker_api.data_plane.artifacts import ArtifactSummary\n"
        "payload = json.load(sys.stdin)\n"
        "out = {}\n"
        "for kind in payload['kinds']:\n"
        "    try:\n"
        "        ArtifactSummary.model_validate({**payload['body'], 'kind': kind})\n"
        "        out[kind] = True\n"
        "    except Exception:\n"
        "        out[kind] = False\n"
        "print(json.dumps(out))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        input=json.dumps({"kinds": kinds, "body": body}),
        cwd=root,
        env=child_env(PYTHONPATH=str(root / SRC)),
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT,
    )
    if done.returncode != 0:
        raise AssertionError(f"the binding child failed: {done.stderr[-800:]}")
    return {kind: bool(verdict) for kind, verdict in json.loads(done.stdout).items()}


# CR15-1 — the kind enum spells the chip `Codebase map` with one space in the two schemas and the
# paths' kind query, the three equal FR-RD-001's list, and the three-space spelling is nowhere under
# api/data-plane.
def test_cr15_01_the_kind_enum_is_one_space_in_all_three_places_and_three_spaces_nowhere(
    root: Path = ROOT,
) -> None:
    failures: list[str] = []
    if not (root / DATA_DIR).is_dir():
        failures.append(f"premise: {DATA_DIR} is absent under {root}")
    for place, values in enum_values(root).items():
        if values is None:
            failures.append(f"{place} holds no kind enum")
        elif place == "paths kind query" and values != QUERY_KINDS:
            failures.append(f"{place} is {values!r}, expected {QUERY_KINDS!r}")
        elif place != "paths kind query" and values != KINDS:
            failures.append(f"{place} is {values!r}, expected {KINDS!r}")
    for hit in three_space_hits(root):
        failures.append(f"three spaces in {hit}")
    assert failures == []


# CR15-2 — both status descriptions name the third form, `published · ‹time›`, beside the two of
# AS-RD-01, and still cite AS-RD-01.
def test_cr15_02_both_status_descriptions_name_the_third_form_and_cite_as_rd_01(
    root: Path = ROOT,
) -> None:
    failures: list[str] = []
    for name in ("Artifact", "ArtifactSummary"):
        text = status_description(root, name)
        if text is None:
            failures.append(f"premise: {name}.status has no description")
            continue
        for form in STATUS_FORMS:
            if form not in text:
                failures.append(f"{name}.status does not name the form {form!r}")
        if CITED not in text:
            failures.append(f"{name}.status does not cite {CITED}")
    assert failures == []


def _check_internal_error(root: Path, operation_id: str) -> list[str]:
    """The failures of one read's 500: declared as the new problem, its example present under the
    operation's examples, and the example conforms with the gateway's detail."""
    failures: list[str] = []
    operation = _operation(root, operation_id)
    if operation is None:
        return [f"premise: the artifacts path file holds no operation {operation_id}"]
    responses = {str(code): spelled for code, spelled in (operation.get("responses") or {}).items()}
    spelled = responses.get("500")
    if not isinstance(spelled, dict):
        return [f"{operation_id} documents no 500"]
    media = (spelled.get("content") or {}).get("application/problem+json")
    schema = media.get("schema") if isinstance(media, dict) else None
    ref = schema.get("$ref") if isinstance(schema, dict) else None
    if not isinstance(ref, str):
        return [f"{operation_id}'s 500 holds no application/problem+json schema $ref"]
    wanted = (root / SCHEMAS / NEW_PROBLEM).resolve()
    target = (root / PATHS_FILE).parent / ref.partition("#")[0]
    if target.resolve() != wanted:
        failures.append(f"{operation_id}'s 500 is {ref!r}, not {NEW_PROBLEM}")
    if not wanted.is_file():
        return failures + [f"premise: {_rel(root, wanted)} is absent"]
    examples = (media or {}).get("examples") or {}
    entry = examples.get(CASE) if isinstance(examples, dict) else None
    example_ref = entry.get("$ref") if isinstance(entry, dict) else None
    if not isinstance(example_ref, str):
        return failures + [f"{operation_id}'s 500 has no example {CASE}"]
    example_file = (root / PATHS_FILE).parent / example_ref.partition("#")[0]
    expected = (root / EXAMPLES_DIR / f"{operation_id}.{CASE}.yaml").resolve()
    if example_file.resolve() != expected:
        failures.append(f"the {CASE} example is {example_ref!r}, expected {expected.name}")
    if not expected.is_file():
        return failures + [f"premise: {_rel(root, expected)} is absent"]
    value = (_load(expected) or {}).get("value")
    if not isinstance(value, dict):
        return failures + [f"{_rel(root, expected)} holds no mapping as its value"]
    if value.get("detail") != INTERNAL_DETAIL:
        failures.append(f"the example's detail is {value.get('detail')!r}, not {INTERNAL_DETAIL!r}")
    if value.get("status") != 500 or value.get("code") != "internal_error":
        failures.append("the example is not status 500 with code internal_error")
    problem = _inline(_load(wanted), wanted) or {}
    problem_schema = problem.get(PROBLEM_NAME, problem)
    for error in jsonschema.Draft202012Validator(problem_schema).iter_errors(value):
        failures.append(f"the example fails {PROBLEM_NAME}: {error.message}")
    return failures


# CR15-3 — artifacts_getArtifact declares its 500 as Problem500InternalError, and the example
# `internal-error-500` validates against it and carries the gateway's detail.
def test_cr15_03_get_artifact_declares_the_500_and_its_example_validates(
    root: Path = ROOT,
) -> None:
    assert _check_internal_error(root, "artifacts_getArtifact") == []


# CR15-4 — artifacts_getArtifactContent declares the same 500, with its own example.
def test_cr15_04_get_artifact_content_declares_the_500_and_its_example_validates(
    root: Path = ROOT,
) -> None:
    assert _check_internal_error(root, "artifacts_getArtifactContent") == []


# CR15-5 — the generated Python binding takes `Codebase map` as the kind and refuses the three-space
# spelling. The control row is the `Plan` kind of the ok example, so a body the binding cannot read
# stops the row with a premise rather than passing or failing on the kind.
def test_cr15_05_the_generated_binding_accepts_one_space_and_refuses_three(
    root: Path = ROOT,
) -> None:
    failures: list[str] = []
    if not (root / BINDING).is_file():
        failures.append(f"premise: {_rel(root, root / BINDING)} is absent")
    example = _load(root / EXAMPLES_DIR / "artifacts_getArtifact.ok.yaml") or {}
    value = example.get("value") if isinstance(example, dict) else None
    if not isinstance(value, dict):
        failures.append("premise: the ok example holds no value")
    else:
        body = {key: value[key] for key in ("id", "run", "status", "title") if key in value}
        if not failures:
            verdicts = binding_verdicts(root, ["Plan", ONE_SPACE, THREE_SPACES], body)
            if verdicts.get("Plan") is not True:
                failures.append("premise: the binding refuses the control kind Plan")
            if verdicts.get(ONE_SPACE) is not True:
                failures.append(f"the binding refuses {ONE_SPACE!r}")
            if verdicts.get(THREE_SPACES) is not False:
                failures.append(f"the binding accepts {THREE_SPACES!r}")
    assert failures == []
