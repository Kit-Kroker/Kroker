"""027 T404: the `--pending <file>` option of `scripts/contracts/diff_emitted.py`.

With the option the contract side is the bundle without the listed operations (and the components
no remaining operation reaches); the emitted side is brought to the bundle's form: the server prefix
off its path keys, the document-level members and the security schemes taken from the contract, the
unreachable components pruned. Operations are never altered or dropped on the emitted side.

Every error row first runs a valid `--pending` (an empty list, an identical pair) and requires exit
0: the old script knows no such option and exits 2 for any argument, so without that control an
error row would pass for the wrong reason.
"""

import importlib
from pathlib import Path

import pytest
import yaml

PREFIX = "/ingest/v1"


@pytest.fixture(scope="session")
def real_oasdiff():
    return importlib.import_module("scripts.contracts.oasdiff").binary()


def mod():
    return importlib.import_module("scripts.contracts.diff_emitted")


def write(path: Path, doc) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return path


def operation(oid: str, schema=None) -> dict:
    body = schema if schema is not None else {"type": "string"}
    return {
        "get": {
            "operationId": oid,
            "responses": {
                "200": {"description": "ok", "content": {"application/json": {"schema": body}}}
            },
        }
    }


def reference(name: str) -> dict:
    return {"$ref": f"#/components/schemas/{name}"}


def contract(tmp_path: Path, paths: dict, components=None, **members) -> Path:
    """A one-file `api/ingest/openapi.yaml` in a checkout; paths are relative to the prefix."""
    doc = {
        "openapi": "3.1.0",
        "info": {"title": "Pending widgets", "version": "1.0.0"},
        "servers": [{"url": PREFIX}],
        "paths": paths,
    }
    if components is not None:
        doc["components"] = components
    doc.update(members)
    root = tmp_path / "root"
    write(root / "api" / "ingest" / "openapi.yaml", doc)
    return root


def emitted_doc(paths: dict, components=None, **members) -> dict:
    """What the server emits: its paths carry the prefix, and its own document-level members."""
    doc = {
        "openapi": "3.1.0",
        "info": {"title": "From the emitter", "version": "9.9.9"},
        "servers": [{"url": "/"}],
        "paths": {PREFIX + key: value for key, value in paths.items()},
    }
    if components is not None:
        doc["components"] = components
    doc.update(members)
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


def run(emitted: Path, pending: Path, root: Path, tool, *, order: str = "after"):
    if order == "before":
        argv = ["--pending", str(pending), str(emitted), "ingest"]
    else:
        argv = [str(emitted), "ingest", "--pending", str(pending)]
    return mod().main(argv, root=root, tool=tool)


def passed(emitted: Path) -> str:
    return (
        f"diff_emitted ingest: api/ingest/openapi.yaml -> {emitted}\n"
        f"check diff_emitted ok: {emitted} equals the ingest contract\n"
    )


def control(tmp_path: Path, root: Path, paths: dict, tool, capsys) -> None:
    """A valid `--pending` that must pass: the option works, or the error rows mean nothing."""
    same = emitted_file(tmp_path / "control", emitted_doc(paths))
    empty = as_pending(tmp_path / "control", {"ingest": []})
    assert run(same, empty, root, tool) == 0, capsys.readouterr()
    capsys.readouterr()


# --- accepted: the contract side loses the pending operations -----------------------------------


def test_p01_a_listed_operation_is_removed_from_the_contract_and_its_path_item_goes(
    real_oasdiff, tmp_path, capsys
):
    root = contract(
        tmp_path,
        {"/projects": operation("listProjects"), "/pending": operation("createPending")},
    )
    emitted = emitted_file(tmp_path, emitted_doc({"/projects": operation("listProjects")}))
    pending = as_pending(tmp_path, {"ingest": ["createPending"]})
    assert run(emitted, pending, root, real_oasdiff) == 0
    assert capsys.readouterr() == (passed(emitted), "")


def test_p02_the_option_may_come_before_the_positional_arguments(real_oasdiff, tmp_path, capsys):
    root = contract(tmp_path, {"/projects": operation("listProjects")})
    emitted = emitted_file(tmp_path, emitted_doc({"/projects": operation("listProjects")}))
    pending = as_pending(tmp_path, {"ingest": []})
    assert run(emitted, pending, root, real_oasdiff, order="before") == 0
    assert capsys.readouterr() == (passed(emitted), "")


def test_p03_a_component_only_a_pending_operation_reaches_is_pruned_transitively(
    real_oasdiff, tmp_path, capsys
):
    components = {
        "schemas": {
            "Kept": {"type": "string"},
            "Outer": {"type": "object", "properties": {"inner": reference("Inner")}},
            "Inner": {"type": "string"},
        }
    }
    root = contract(
        tmp_path,
        {
            "/kept": operation("listKept", reference("Kept")),
            "/pending": operation("createPending", reference("Outer")),
        },
        components,
    )
    emitted = emitted_file(
        tmp_path,
        emitted_doc(
            {"/kept": operation("listKept", reference("Kept"))},
            {"schemas": {"Kept": {"type": "string"}}},
        ),
    )
    pending = as_pending(tmp_path, {"ingest": ["createPending"]})
    assert run(emitted, pending, root, real_oasdiff) == 0
    assert capsys.readouterr() == (passed(emitted), "")


def test_p04_a_contract_component_no_remaining_operation_reaches_is_pruned(
    real_oasdiff, tmp_path, capsys
):
    components = {"schemas": {"Kept": {"type": "string"}, "Orphan": {"type": "integer"}}}
    root = contract(tmp_path, {"/kept": operation("listKept", reference("Kept"))}, components)
    emitted = emitted_file(
        tmp_path,
        emitted_doc(
            {"/kept": operation("listKept", reference("Kept"))},
            {"schemas": {"Kept": {"type": "string"}}},
        ),
    )
    pending = as_pending(tmp_path, {"ingest": []})
    assert run(emitted, pending, root, real_oasdiff) == 0
    assert capsys.readouterr() == (passed(emitted), "")


@pytest.mark.parametrize("emitter_has", ["nothing", "other"])
def test_p05_security_schemes_are_kept_on_the_contract_and_taken_from_it_on_the_emitted_side(
    emitter_has, real_oasdiff, tmp_path, capsys
):
    schemes = {"bearer": {"type": "http", "scheme": "bearer"}}
    root = contract(tmp_path, {"/kept": operation("listKept")}, {"securitySchemes": schemes})
    components = None
    if emitter_has == "other":
        apikey = {"type": "apiKey", "in": "header", "name": "k"}
        components = {"securitySchemes": {"apiKey": apikey}}
    emitted = emitted_file(tmp_path, emitted_doc({"/kept": operation("listKept")}, components))
    pending = as_pending(tmp_path, {"ingest": []})
    assert run(emitted, pending, root, real_oasdiff) == 0
    assert capsys.readouterr() == (passed(emitted), "")


def test_p06_the_document_level_members_are_taken_from_the_contract(real_oasdiff, tmp_path, capsys):
    schemes = {"bearer": {"type": "http", "scheme": "bearer"}}
    root = contract(
        tmp_path,
        {"/kept": operation("listKept")},
        {"securitySchemes": schemes},
        security=[{"bearer": []}],
        tags=[{"name": "Projects"}],
        **{"x-kroker-notes": "the contract's note"},
    )
    emitted = emitted_file(
        tmp_path,
        emitted_doc(
            {"/kept": operation("listKept")},
            {"securitySchemes": schemes},
            security=[],
            tags=[{"name": "Emitter"}],
            **{"x-kroker-notes": "the emitter's note"},
        ),
    )
    pending = as_pending(tmp_path, {"ingest": []})
    assert run(emitted, pending, root, real_oasdiff) == 0
    assert capsys.readouterr() == (passed(emitted), "")


def test_p07_a_component_the_emitter_adds_and_nothing_reaches_is_pruned_too(
    real_oasdiff, tmp_path, capsys
):
    root = contract(
        tmp_path,
        {"/kept": operation("listKept", reference("Kept"))},
        {"schemas": {"Kept": {"type": "string"}}},
    )
    emitted = emitted_file(
        tmp_path,
        emitted_doc(
            {"/kept": operation("listKept", reference("Kept"))},
            {"schemas": {"Kept": {"type": "string"}, "Stray": {"type": "boolean"}}},
        ),
    )
    pending = as_pending(tmp_path, {"ingest": []})
    assert run(emitted, pending, root, real_oasdiff) == 0
    assert capsys.readouterr() == (passed(emitted), "")


# --- differences: the operations are compared as they are, and nothing is dropped ----------------


def assert_differs(code, out, err):
    assert code == 1, (code, out, err)
    assert out == "", out
    assert err != "", err


def test_d01_an_emitted_operation_that_is_still_listed_as_pending_is_a_difference(
    real_oasdiff, tmp_path, capsys
):
    paths = {"/kept": operation("listKept"), "/pending": operation("createPending")}
    root = contract(tmp_path, paths)
    emitted = emitted_file(tmp_path, emitted_doc(paths))
    pending = as_pending(tmp_path, {"ingest": ["createPending"]})
    assert_differs(run(emitted, pending, root, real_oasdiff), *capsys.readouterr())


def test_d02_a_path_outside_the_server_prefix_is_a_difference_and_is_not_dropped(
    real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, {"/kept": operation("listKept")})
    doc = emitted_doc({"/kept": operation("listKept")})
    doc["paths"]["/elsewhere/thing"] = operation("elsewhereThing")
    emitted = emitted_file(tmp_path, doc)
    pending = as_pending(tmp_path, {"ingest": []})
    assert_differs(run(emitted, pending, root, real_oasdiff), *capsys.readouterr())


def test_d03_a_contract_operation_the_emitter_lacks_is_a_difference(real_oasdiff, tmp_path, capsys):
    root = contract(tmp_path, {"/kept": operation("listKept"), "/other": operation("otherOne")})
    emitted = emitted_file(tmp_path, emitted_doc({"/kept": operation("listKept")}))
    pending = as_pending(tmp_path, {"ingest": []})
    assert_differs(run(emitted, pending, root, real_oasdiff), *capsys.readouterr())


def test_d04_an_emitted_operation_the_contract_does_not_have_is_a_difference(
    real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, {"/kept": operation("listKept")})
    emitted = emitted_file(
        tmp_path,
        emitted_doc({"/kept": operation("listKept"), "/extra": operation("extraOne")}),
    )
    pending = as_pending(tmp_path, {"ingest": []})
    assert_differs(run(emitted, pending, root, real_oasdiff), *capsys.readouterr())


def test_d05_a_component_a_kept_operation_reaches_must_match_on_the_emitted_side(
    real_oasdiff, tmp_path, capsys
):
    root = contract(
        tmp_path,
        {"/kept": operation("listKept", reference("Kept"))},
        {"schemas": {"Kept": {"type": "string"}}},
    )
    emitted = emitted_file(
        tmp_path,
        emitted_doc(
            {"/kept": operation("listKept", reference("Kept"))},
            {"schemas": {"Kept": {"type": "integer"}}},
        ),
    )
    pending = as_pending(tmp_path, {"ingest": []})
    assert_differs(run(emitted, pending, root, real_oasdiff), *capsys.readouterr())


# --- errors: exit 2, nothing on stdout, and a bad file is never a verdict ----------------------

BAD_LISTS = [
    pytest.param("missing", id="file-missing"),
    pytest.param("directory", id="file-is-a-directory"),
    pytest.param("ingest: [createPending", id="not-yaml"),
    pytest.param("- createPending\n", id="top-level-list"),
    pytest.param("sdlc: [createPending]\n", id="plane-not-a-plane"),
    pytest.param("ingest: createPending\n", id="value-not-a-list"),
    pytest.param("ingest:\n", id="value-null"),
    pytest.param("ingest: [noSuchOperation]\n", id="id-not-in-the-contract"),
    pytest.param("ingest: [createPending, createPending]\n", id="duplicate-id"),
]
PAIR = {"/kept": operation("listKept"), "/pending": operation("createPending")}


@pytest.mark.parametrize("bad", BAD_LISTS)
def test_e01_an_unusable_pending_file_returns_2_and_writes_nothing_to_stdout(
    bad, real_oasdiff, tmp_path, capsys
):
    root = contract(tmp_path, PAIR)
    control(tmp_path, root, PAIR, real_oasdiff, capsys)
    emitted = emitted_file(tmp_path, emitted_doc({"/kept": operation("listKept")}))
    if bad == "missing":
        pending = tmp_path / "pending" / "absent.yaml"
    elif bad == "directory":
        pending = tmp_path / "pending"
        pending.mkdir(parents=True, exist_ok=True)
    else:
        pending = pending_file(tmp_path, bad)
    code = run(emitted, pending, root, real_oasdiff)
    out, err = capsys.readouterr()
    assert (code, out) == (2, ""), (code, out, err)
    assert err != "", err


def test_e02_a_pending_option_with_no_file_returns_2(real_oasdiff, tmp_path, capsys):
    root = contract(tmp_path, {"/kept": operation("listKept")})
    control(tmp_path, root, {"/kept": operation("listKept")}, real_oasdiff, capsys)
    emitted = emitted_file(tmp_path, emitted_doc({"/kept": operation("listKept")}))
    code = mod().main([str(emitted), "ingest", "--pending"], root=root, tool=real_oasdiff)
    out, err = capsys.readouterr()
    assert (code, out) == (2, ""), (code, out, err)
    assert err != "", err


def test_e03_a_bad_pending_file_is_an_error_even_when_the_emitted_matches(
    real_oasdiff, tmp_path, capsys
):
    paths = {"/kept": operation("listKept")}
    root = contract(tmp_path, paths)
    control(tmp_path, root, paths, real_oasdiff, capsys)
    emitted = emitted_file(tmp_path, emitted_doc(paths))
    pending = as_pending(tmp_path, {"ingest": ["noSuchOperation"]})
    code = run(emitted, pending, root, real_oasdiff)
    out, err = capsys.readouterr()
    assert (code, out) == (2, ""), (code, out, err)
