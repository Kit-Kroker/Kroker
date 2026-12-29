"""027 T404 (stage BE-4): `diff_emitted --pending` and the ratchet, under hostile input.

Contract: .workspace/tmp/be4/t404/contract.md. These rows are adversarial: a pending file that is
not what it claims to be exits 2 and writes nothing to stdout; a component cycle that only a pending
operation reaches is pruned from the contract side, whatever its kind; a path that is only a look-
alike of the server prefix is a difference, never dropped; an emitted operation that is still listed
as pending is a difference, wherever the emitter put it; and the ratchet against `main` cannot be
skipped by a repository that has no `main` ref.

Every row first runs a valid `--pending` (an empty list over an identical pair) and requires exit 0.
The option does not exist yet, so the control fails first and every row is RED for that reason until
it lands; the control keeps a row from passing by accident once it does.

The ratchet rows copy the real `tests/conformance/test_pending.py` into a temporary repository and
run its `q06` there, so the outcome is the test's own, not a re-implementation of it.
"""

import importlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "/ingest/v1"
RATCHET_FILES = (
    "tests/conformance/test_pending.py",
    "tests/conformance/emit_kit.py",
    "tests/conformance/pending_operations.yaml",
    "scripts/contracts/bundle.py",
)
GIT = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")


def mod():
    return importlib.import_module("scripts.contracts.diff_emitted")


@pytest.fixture(scope="session")
def real_oasdiff():
    return importlib.import_module("scripts.contracts.oasdiff").binary()


def operation(oid: str, schema=None, method: str = "get") -> dict:
    body = schema if schema is not None else {"type": "string"}
    return {
        method: {
            "operationId": oid,
            "responses": {
                "200": {"description": "ok", "content": {"application/json": {"schema": body}}}
            },
        }
    }


def ref(name: str, kind: str = "schemas") -> dict:
    return {"$ref": f"#/components/{kind}/{name}"}


def write(path: Path, doc) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return path


def contract(tmp_path: Path, paths: dict, components=None) -> Path:
    """A one-file `api/ingest/openapi.yaml` in a checkout; its paths are relative to the prefix."""
    doc = {
        "openapi": "3.1.0",
        "info": {"title": "Pending widgets", "version": "1.0.0"},
        "servers": [{"url": PREFIX}],
        "paths": paths,
    }
    if components is not None:
        doc["components"] = components
    root = tmp_path / "root"
    write(root / "api" / "ingest" / "openapi.yaml", doc)
    return root


def emitted_mirror(paths: dict, components=None) -> dict:
    """What the server emits for `paths`: the prefix on every path, the emitter's own members."""
    return emitted_raw({PREFIX + key: value for key, value in paths.items()}, components)


def emitted_raw(paths: dict, components=None) -> dict:
    """An emitted document whose path keys are exactly as given."""
    doc = {
        "openapi": "3.1.0",
        "info": {"title": "From the emitter", "version": "9.9.9"},
        "servers": [{"url": "/"}],
        "paths": dict(paths),
    }
    if components is not None:
        doc["components"] = components
    return doc


def emitted_file(tmp_path: Path, doc) -> Path:
    return write(tmp_path / "out" / "emitted.yaml", doc)


def pending_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "pending" / "pending.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def as_pending(tmp_path: Path, data) -> Path:
    return pending_file(tmp_path, yaml.safe_dump(data, sort_keys=False))


def run(emitted: Path, pending: Path, root: Path, tool) -> int:
    argv = [str(emitted), "ingest", "--pending", str(pending)]
    return mod().main(argv, root=root, tool=tool)


def check(tmp_path, root, emitted_doc, pending_data, tool, capsys) -> tuple[int, str, str]:
    """Run the step on an emitted document and a pending mapping; the exit and both streams."""
    code = run(emitted_file(tmp_path, emitted_doc), as_pending(tmp_path, pending_data), root, tool)
    out, err = capsys.readouterr()
    return code, out, err


def control(tmp_path, root, paths, components, tool, capsys) -> None:
    """A valid `--pending` that must pass: the option works, or the rows below mean nothing."""
    same = emitted_file(tmp_path / "control", emitted_mirror(paths, components))
    empty = as_pending(tmp_path / "control", {"ingest": []})
    assert run(same, empty, root, tool) == 0, capsys.readouterr()
    capsys.readouterr()


def assert_equal(code: int, out: str, err: str) -> None:
    assert code == 0, (code, out, err)
    assert out.startswith("diff_emitted ingest:"), (out, err)


def assert_differs(code: int, out: str, err: str) -> None:
    assert (code, out) == (1, ""), (code, out, err)


LISTED = {"/kept": operation("listKept")}
PAIR = {"/kept": operation("listKept"), "/pending": operation("createPending")}


# --- h: a hostile pending file is an error, never a verdict ------------------------------------

HOSTILE = [
    pytest.param("ingest: [createPending]\n---\ningest: []\n", id="two-documents"),
    pytest.param("'ingest ': [createPending]\n", id="plane-with-a-trailing-space"),
    pytest.param("Ingest: [createPending]\n", id="plane-in-another-case"),
    pytest.param("ingest: [123]\n", id="id-is-a-number"),
    pytest.param("ingest: [true]\n", id="id-is-a-boolean"),
    pytest.param("ingest: [null]\n", id="id-is-null"),
    pytest.param("ingest: [[createPending]]\n", id="id-is-a-list"),
    pytest.param("ingest: [{operationId: createPending}]\n", id="id-is-a-mapping"),
    pytest.param("ingest: ['']\n", id="id-is-empty"),
    pytest.param("ingest: [CreatePending]\n", id="id-in-another-case"),
    pytest.param("ingest: ['../createPending']\n", id="id-is-a-path"),
    pytest.param('ingest: ["createPending\\n"]\n', id="id-ends-in-a-newline"),
    pytest.param("ingest: [createPend\u0456ng]\n", id="id-with-a-lookalike-letter"),
    pytest.param("ingest: []\ningest: [createPending]\n", id="plane-key-given-twice"),
    pytest.param("ingest: &a [x]\nalso: *a\n", id="second-plane-that-is-no-plane"),
    pytest.param(
        "a: &a [x, x, x, x]\nb: &b [*a, *a, *a, *a]\ningest: *b\n", id="alias-of-lists-of-lists"
    ),
]


@pytest.mark.parametrize("text", HOSTILE)
def test_h01_a_hostile_pending_file_returns_2_and_writes_nothing_to_stdout(
    text, real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, PAIR)
    control(tmp_path, root, PAIR, None, real_oasdiff, capsys)
    emitted = emitted_file(tmp_path, emitted_mirror(LISTED))
    code = run(emitted, pending_file(tmp_path, text), root, real_oasdiff)
    out, err = capsys.readouterr()
    assert (code, out) == (2, ""), (code, out, err)
    assert err.strip(), err


# --- c: component pruning, cycles and kinds ----------------------------------------------------


def test_c01_a_component_cycle_only_a_pending_operation_reaches_is_pruned(
    real_oasdiff, tmp_path, capsys
):
    components = {
        "schemas": {
            "A": {"type": "object", "properties": {"b": ref("B")}},
            "B": {"type": "object", "properties": {"a": ref("A")}},
        }
    }
    paths = {"/kept": operation("listKept"), "/pending": operation("createPending", ref("A"))}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path, root, emitted_mirror(LISTED), {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_equal(code, out, err)


def test_c02_a_self_referencing_component_only_a_pending_operation_reaches_is_pruned(
    real_oasdiff, tmp_path, capsys
):
    components = {"schemas": {"S": {"type": "object", "properties": {"me": ref("S")}}}}
    paths = {"/kept": operation("listKept"), "/pending": operation("createPending", ref("S"))}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path, root, emitted_mirror(LISTED), {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_equal(code, out, err)


def test_c03_a_three_component_cycle_reached_only_through_a_pending_chain_is_pruned(
    real_oasdiff, tmp_path, capsys
):
    components = {
        "schemas": {
            "A": {"type": "object", "properties": {"b": ref("B")}},
            "B": {"type": "object", "properties": {"c": ref("C")}},
            "C": {"type": "object", "properties": {"a": ref("A")}},
        }
    }
    paths = {"/kept": operation("listKept"), "/pending": operation("createPending", ref("B"))}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path, root, emitted_mirror(LISTED), {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_equal(code, out, err)


def test_c04_a_cycle_a_kept_operation_reaches_stays_on_both_sides(real_oasdiff, tmp_path, capsys):
    """Guard: a cycle reached from a kept operation is kept, and the walk over it terminates."""
    components = {
        "schemas": {
            "A": {"type": "object", "properties": {"b": ref("B")}},
            "B": {"type": "object", "properties": {"a": ref("A")}},
        }
    }
    paths = {"/kept": operation("listKept", ref("A")), "/pending": operation("createPending")}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    kept = {"/kept": operation("listKept", ref("A"))}
    code, out, err = check(
        tmp_path,
        root,
        emitted_mirror(kept, components),
        {"ingest": ["createPending"]},
        real_oasdiff,
        capsys,
    )
    assert_equal(code, out, err)


def test_c05_a_schema_only_pending_reaches_is_pruned_though_a_response_shares_its_name(
    real_oasdiff, tmp_path, capsys
):
    """A component is named by kind: schemas.Widget (pending only), not responses.Widget (kept)."""
    kept = {
        "get": {
            "operationId": "listKept",
            "responses": {"200": ref("Widget", kind="responses")},
        }
    }
    components = {
        "schemas": {"Widget": {"type": "string"}},
        "responses": {"Widget": {"description": "ok"}},
    }
    paths = {"/kept": kept, "/pending": operation("createPending", ref("Widget"))}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    emitted = {"/kept": kept}
    code, out, err = check(
        tmp_path,
        root,
        emitted_mirror(emitted, {"responses": {"Widget": {"description": "ok"}}}),
        {"ingest": ["createPending"]},
        real_oasdiff,
        capsys,
    )
    assert_equal(code, out, err)


def test_c06_a_component_named_only_in_a_description_string_is_not_a_reference(
    real_oasdiff, tmp_path, capsys
):
    """The kept operation's text mentions #/components/schemas/Ghost; no $ref reaches Ghost."""
    kept = {
        "get": {
            "operationId": "listKept",
            "description": "see #/components/schemas/Ghost for details",
            "responses": {"200": {"description": "ok"}},
        }
    }
    components = {"schemas": {"Ghost": {"type": "string"}}}
    paths = {"/kept": kept, "/pending": operation("createPending")}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path,
        root,
        emitted_mirror({"/kept": kept}),
        {"ingest": ["createPending"]},
        real_oasdiff,
        capsys,
    )
    assert_equal(code, out, err)


def test_c07_a_path_whose_every_operation_is_pending_goes_entirely(real_oasdiff, tmp_path, capsys):
    """Both operations of /pending are listed: the path item goes, not an empty one left behind."""
    paths = {
        "/kept": operation("listKept"),
        "/pending": {**operation("createPending"), **operation("updatePending", method="post")},
    }
    root = contract(tmp_path, paths)
    control(tmp_path, root, paths, None, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path,
        root,
        emitted_mirror(LISTED),
        {"ingest": ["createPending", "updatePending"]},
        real_oasdiff,
        capsys,
    )
    assert_equal(code, out, err)


def test_c08_parameters_and_request_bodies_a_pending_operation_reaches_are_pruned(
    real_oasdiff, tmp_path, capsys
):
    components = {
        "parameters": {"P": {"name": "p", "in": "query", "schema": {"type": "string"}}},
        "requestBodies": {
            "Body": {"content": {"application/json": {"schema": {"type": "string"}}}}
        },
    }
    pending = {
        "post": {
            "operationId": "createPending",
            "parameters": [ref("P", kind="parameters")],
            "requestBody": ref("Body", kind="requestBodies"),
            "responses": {"200": {"description": "ok"}},
        }
    }
    paths = {"/kept": operation("listKept"), "/pending": pending}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path, root, emitted_mirror(LISTED), {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_equal(code, out, err)


# --- e: an emitted operation that is still listed as pending is a difference -------------------


def test_e01_a_pending_operation_emitted_under_another_path_is_a_difference(
    real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, PAIR)
    control(tmp_path, root, PAIR, None, real_oasdiff, capsys)
    moved = {"/kept": operation("listKept"), "/moved": operation("createPending")}
    code, out, err = check(
        tmp_path, root, emitted_mirror(moved), {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_differs(code, out, err)


@pytest.mark.parametrize(
    "path", ["/ingest/v10/pending", "/ingest/v1beta/pending", "/INGEST/V1/pending"]
)
def test_e02_a_pending_operation_under_a_look_alike_prefix_is_a_difference_not_dropped(
    path, real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, PAIR)
    control(tmp_path, root, PAIR, None, real_oasdiff, capsys)
    emitted = emitted_raw(
        {PREFIX + "/kept": operation("listKept"), path: operation("createPending")}
    )
    code, out, err = check(
        tmp_path, root, emitted, {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_differs(code, out, err)


def test_e03_a_pending_operation_under_another_method_is_a_difference(
    real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, PAIR)
    control(tmp_path, root, PAIR, None, real_oasdiff, capsys)
    moved = {"/kept": operation("listKept"), "/pending": operation("createPending", method="post")}
    emitted = emitted_mirror(moved)
    code, out, err = check(
        tmp_path, root, emitted, {"ingest": ["createPending"]}, real_oasdiff, capsys
    )
    assert_differs(code, out, err)


def test_e04_a_component_only_the_emitted_pending_operation_reaches_is_a_difference(
    real_oasdiff, tmp_path, capsys
):
    components = {"schemas": {"Pending": {"type": "string"}}}
    paths = {"/kept": operation("listKept"), "/pending": operation("createPending", ref("Pending"))}
    root = contract(tmp_path, paths, components)
    control(tmp_path, root, paths, components, real_oasdiff, capsys)
    code, out, err = check(
        tmp_path,
        root,
        emitted_mirror(paths, components),
        {"ingest": ["createPending"]},
        real_oasdiff,
        capsys,
    )
    assert_differs(code, out, err)


# --- l: a look-alike of the server prefix is a difference, never a dropped path ----------------


@pytest.mark.parametrize(
    "path",
    [
        "/ingest/v10/extra",
        "/ingest/v1beta/extra",
        "/Ingest/v1/extra",
        "/ingest/v1extra",
        "/ingest/v1x/extra",
        "/ingest/v1",
    ],
)
def test_l01_an_emitted_path_outside_the_prefix_is_a_difference_and_is_not_dropped(
    path, real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, LISTED)
    control(tmp_path, root, LISTED, None, real_oasdiff, capsys)
    emitted = emitted_raw({PREFIX + "/kept": operation("listKept"), path: operation("extraOp")})
    code, out, err = check(tmp_path, root, emitted, {"ingest": []}, real_oasdiff, capsys)
    assert_differs(code, out, err)


@pytest.mark.parametrize("suffix", ["/kept/", "//kept"])
def test_l02_a_path_inside_the_prefix_that_differs_by_a_slash_is_a_difference(
    suffix, real_oasdiff, tmp_path, capsys
):
    """OpenAPI paths are exact: `/kept/` is not `/kept`, and no normaliser may make them equal."""
    root = contract(tmp_path, LISTED)
    control(tmp_path, root, LISTED, None, real_oasdiff, capsys)
    emitted = emitted_raw({PREFIX + suffix: operation("listKept")})
    code, out, err = check(tmp_path, root, emitted, {"ingest": []}, real_oasdiff, capsys)
    assert_differs(code, out, err)


def test_l03_the_bare_prefix_as_a_path_is_a_difference(real_oasdiff, tmp_path, capsys):
    root = contract(tmp_path, LISTED)
    control(tmp_path, root, LISTED, None, real_oasdiff, capsys)
    emitted = emitted_raw({PREFIX: operation("rootOp"), PREFIX + "/kept": operation("listKept")})
    code, out, err = check(tmp_path, root, emitted, {"ingest": []}, real_oasdiff, capsys)
    assert_differs(code, out, err)


# --- r: the ratchet against main, run for real in a temporary repository -----------------------

SUMMARY = re.compile(r"(\d+) (passed|failed|skipped|errors?)\b")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *GIT, *args], cwd=cwd, check=True, capture_output=True, text=True)


def ratchet_outcome(
    tmp_path: Path, *, branch: str = "main", main_has_file: bool = True, grown: bool = False
) -> str:
    """Run test_pending.py's q06 in a repository built from the real files; 'passed', 'skipped' or
    'failed'. The repository's only branch is `branch`. `main_has_file` False leaves the list out
    of that branch's commit; `grown` adds an id to the working copy after the commit."""
    sandbox = tmp_path / "sandbox"
    for rel in RATCHET_FILES:
        target = sandbox / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    (sandbox / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (sandbox / "tests" / "conftest.py").write_text(
        "import os\n\n\ndef child_env(**overrides):\n"
        "    env = dict(os.environ)\n    env.update(overrides)\n    return env\n",
        encoding="utf-8",
    )
    for package in ("scripts/__init__.py", "scripts/contracts/__init__.py"):
        (sandbox / package).write_text("", encoding="utf-8")
    listed = sandbox / "tests" / "conformance" / "pending_operations.yaml"
    _git(sandbox, "init", "-q", "-b", branch)
    if not main_has_file:
        listed.unlink()
    _git(sandbox, "add", "-A")
    _git(sandbox, "commit", "-q", "-m", "base")
    if not main_has_file:
        listed.write_text(
            (ROOT / "tests/conformance/pending_operations.yaml").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    if grown:
        data = yaml.safe_load(listed.read_text(encoding="utf-8"))
        data["control-plane"] = sorted([*data["control-plane"], "zzzNewOperation"])
        listed.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/conformance/test_pending.py", "-k", "q06",
         "-o", "addopts=", "-p", "no:cacheprovider", "-q", "-rs"],
        cwd=sandbox, env={**os.environ, "PYTHONPATH": str(sandbox)},
        capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    counts = {kind: int(n) for n, kind in SUMMARY.findall(done.stdout)}
    assert sum(counts.values()) == 1, done.stdout[-800:]
    if counts.get("skipped"):
        return "skipped"
    if counts.get("failed") or counts.get("error") or counts.get("errors"):
        return "failed"
    return "passed"


def test_r00_the_ratchet_run_is_real_and_an_unchanged_list_passes(tmp_path):
    assert ratchet_outcome(tmp_path / "a") == "passed"


def test_r01_a_list_grown_against_main_fails_the_ratchet(tmp_path):
    assert ratchet_outcome(tmp_path / "a", grown=True) == "failed"


def test_r02_a_list_grown_with_no_main_branch_fails_and_is_not_skipped(tmp_path):
    """A missing ref is not "the file is absent on main": the ratchet must not go quiet on it."""
    assert ratchet_outcome(tmp_path / "a", branch="trunk", grown=True) == "failed"


def test_r03_a_file_absent_on_main_is_nothing_to_compare_and_skips_as_the_contract_says(tmp_path):
    assert ratchet_outcome(tmp_path / "a", main_has_file=False, grown=True) == "skipped"
