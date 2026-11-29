"""The toolchain's redirects, the refusals: what examples and documents must not slip past (B).

Complements `test_redirects.py` (the fixtures' builders, the helpers and R01 to R17). This file
pins the chaos rows C01 to C14 on the refusals of D2, D4, D5, D6 and Part G of the contract
`.workspace/tmp/2026-11-29-p7-redirects-contract.md`, written by qa-chaos. Each row writes its own
fixture under `tmp_path`, first shows that the happy state holds on what it does not change, then
puts one claim on a copy of the examples, or on a document it builds, and requires the refusal.
C01 to C08 are the validator's, C09 to C11 the MSW generator's, C12 to C14 the stub's.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

import scripts.contracts.validate_examples as ve
from scripts.contracts.codegen_common import CodegenError
from tests.contracts.test_redirects import (
    START_URL,
    _copy,
    _doc_g,
    _doc_v,
    _document,
    _file,
    _files_g,
    _files_v,
    _findings,
    _gen,
    _listed,
    _mod,
    _on,
    _rewrite,
    _spin,
    _table,
    _write,
)


def _base(tmp_path: Path) -> Path:
    """Document V's examples, unmodified."""
    return _write(tmp_path / "base", _files_v())


def _clean(row: str, base: Path, stem: str) -> None:
    """The validator's premise: no finding on the file the row will change, before it does."""
    found = _on(_findings(base), _file(base, stem))
    assert found == [], f"{row} premise: no finding on {stem}; returned {_listed(found)}"


def _changed(base: Path, target: Path, stem: str, body: dict[str, Any]) -> tuple[Path, Path]:
    """A copy of the set with the one file rewritten: its root, and the file."""
    root = _copy(base, target)
    _rewrite(_file(root, stem), body)
    return root, _file(root, stem)


def _one(claim: str, findings: list[ve.Finding], path: Path, word: str) -> None:
    """Exactly one finding, on `path`, naming `word`."""
    said = f"{claim}; returned {_listed(findings)}"
    assert len(findings) == 1, f"exactly one finding is expected where {said}"
    assert findings[0].path == path, f"the finding is expected on {path.name} where {said}"
    assert word in findings[0].message, f"the finding is expected to name {word} where {said}"


def _names(claim: str, root: Path, path: Path, word: str) -> None:
    """Some finding on `path` names `word`."""
    found = _on(_findings(root), path)
    said = f"{claim}; returned {_listed(found)}"
    assert any(word in finding.message for finding in found), f"{word} is to be named where {said}"


def _declaring(path: str, name: str, header: dict[str, Any]) -> dict[str, Any]:
    """Document V, with the 302 of `path` declaring one header more."""
    document = _doc_v()
    document["paths"][path]["get"]["responses"]["302"]["headers"][name] = header
    return document


def _api_of(directory: Path, document: dict[str, Any]) -> Path:
    """The generator's API directory: `document` as the control plane, an empty data plane."""
    api = directory / "api"
    empty = {"openapi": "3.1.0", "info": {"title": "t", "version": "1"}, "paths": {}}
    for plane, spelled in (("control-plane", document), ("data-plane", empty)):
        (api / plane).mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(spelled, sort_keys=False)
        (api / plane / "openapi.yaml").write_text(text, encoding="utf-8")
    return api


def _generator_premise(tmp_path: Path) -> Path:
    """Document G over its own set generates; returns that set, unmodified."""
    base = _write(tmp_path / "base", _files_g())
    _gen().generate_msw(tmp_path / "ok", _api_of(tmp_path / "premise", _doc_g()), base)
    return base


def _generator_refuses(
    row: str, tmp_path: Path, document: dict[str, Any], examples: Path, words: str
) -> None:
    api = _api_of(tmp_path, document)
    with pytest.raises(CodegenError, match=words):
        written = _gen().generate_msw(tmp_path / "msw", api, examples)
        pytest.fail(f"{row}: the generator is to refuse with {words!r}; returned {written}")


def _stub_refuses(row: str, document: dict[str, Any], examples: Path, words: str) -> None:
    with pytest.raises(_mod().StubError, match=words):
        table = _mod().build_table(document, examples / "control-plane")
        pytest.fail(f"{row}: the stub is to refuse with {words!r}; returned {table}")


# C01 — D4: the lacks clause is every body-less case's, not `ok`'s alone.
def test_c01_a_named_redirect_without_its_location_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "bothWays.redirect-302"
    base = _base(tmp_path)
    _clean("C01", base, stem)
    root, path = _changed(base, tmp_path / "c01", stem, {"summary": "Redirect", "value": None})
    _one(f"C01: {stem} carries no Location", _findings(root), path, "Location")


# C02 — D4: the lacks clause asks no `ok` case to exist.
def test_c02_a_redirect_of_an_operation_without_ok_lacks_its_location_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "twoRedirects.found-302"
    base = _base(tmp_path)
    _clean("C02", base, stem)
    root, path = _changed(base, tmp_path / "c02", stem, {"summary": "Found", "value": None})
    _one(f"C02: {stem} carries no Location", _findings(root), path, "Location")


# C03 — D2: a header's name is matched as the response declares it, without regard to case.
def test_c03_a_header_name_is_matched_without_regard_to_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "startLogin.ok"
    base = _base(tmp_path)
    _clean("C03", base, stem)
    body: dict[str, Any] = {"summary": "x", "headers": {"location": 5}, "value": None}
    root, path = _changed(base, tmp_path / "c03a", stem, body)
    findings = _findings(root)
    said = f"C03: location is 5, in lower case; returned {_listed(findings)}"
    assert len(findings) == 1, f"exactly one finding is expected where {said}"
    assert findings[0].path == path, f"the finding is expected on {path.name} where {said}"
    assert "location" in findings[0].message.lower(), f"the header is to be named where {said}"
    body = {"summary": "x", "headers": {"LOCATION": START_URL}, "value": None}
    root, path = _changed(base, tmp_path / "c03b", stem, body)
    found = _on(_findings(root), path)
    assert found == [], f"C03: LOCATION is the declared header; returned {_listed(found)}"


# C04 — D4: a declared header is held to its schema's own keywords, not to its type alone.
def test_c04_a_header_outside_its_schemas_enum_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "bothWays.redirect-302"
    base = _base(tmp_path)
    _clean("C04", base, stem)
    kind = {"description": "kind", "schema": {"type": "string", "enum": ["list", "page"]}}
    document = _declaring("/both", "X-Kind", kind)
    body = {"summary": "x", "headers": {"Location": "/elsewhere", "X-Kind": "other"}, "value": None}
    root, path = _changed(base, tmp_path / "c04", stem, body)
    findings = ve.validate_examples(document, root / "control-plane")
    _one("C04: X-Kind is 'other', outside its enum", findings, path, "X-Kind")


# C05 — D4: the lacks clause follows "declares", not "required"; a header without a schema is held
# to no schema.
def test_c05_a_declared_header_without_a_schema_is_still_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "startLogin.ok"
    base = _base(tmp_path)
    _clean("C05", base, stem)
    document = _declaring("/login", "X-Trace", {"description": "trace"})
    root = _copy(base, tmp_path / "c05a")
    findings = ve.validate_examples(document, root / "control-plane")
    _one("C05: the file lacks the declared X-Trace", findings, _file(root, stem), "X-Trace")
    headers = {"Location": START_URL, "X-Trace": "anything"}
    body = {"summary": "x", "headers": headers, "value": None}
    root, path = _changed(base, tmp_path / "c05b", stem, body)
    found = _on(ve.validate_examples(document, root / "control-plane"), path)
    assert found == [], f"C05: X-Trace has no schema to refuse it; returned {_listed(found)}"


# C06 — D2: `headers` null and `headers` a string are not a mapping.
def test_c06_headers_null_or_a_string_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "startLogin.ok"
    base = _base(tmp_path)
    _clean("C06", base, stem)
    for name, headers in (("null", None), ("string", "Location: /x")):
        body = {"summary": "x", "headers": headers, "value": None}
        root, path = _changed(base, tmp_path / f"c06-{name}", stem, body)
        _names(f"C06: headers is {headers!r}", root, path, "headers")


# C07 — D4: an empty `headers` mapping is the lacks clause's.
def test_c07_an_empty_mapping_lacks_the_declared_header(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "startLogin.ok"
    base = _base(tmp_path)
    _clean("C07", base, stem)
    body: dict[str, Any] = {"summary": "x", "headers": {}, "value": None}
    root, path = _changed(base, tmp_path / "c07", stem, body)
    _one("C07: headers is empty", _findings(root), path, "Location")


# C08 — D2, D4: an unknown key and a lacking header do not shadow one another.
def test_c08_an_unknown_key_and_a_lacking_header_are_both_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = "startLogin.ok"
    base = _base(tmp_path)
    _clean("C08", base, stem)
    body = {"summary": "x", "value": None, "bogus": 1}
    root, path = _changed(base, tmp_path / "c08", stem, body)
    findings = _findings(root)
    said = f"C08: an unknown key and no Location; returned {_listed(findings)}"
    assert len(findings) == 2, f"exactly two findings are expected where {said}"
    assert [item.path for item in findings] == [path, path], f"both on {path.name} where {said}"
    bogus = [item for item in findings if "bogus" in item.message]
    assert len(bogus) == 1, f"one finding is to name bogus where {said}"
    lacking = [item for item in findings if "Location" in item.message and item not in bogus]
    assert len(lacking) == 1, f"the other finding is to name Location where {said}"


# C09 — D5, Part G (1): the operation declaring a 200 and a 204 has no `ok`: refused.
def test_c09_the_generator_refuses_the_200_and_204_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _generator_premise(tmp_path)
    examples = _write(tmp_path / "examples", _files_v())
    words = r"operation listThings has no ok example"
    _generator_refuses("C09", tmp_path, _doc_v(), examples, words)


# C10 — D5, Part G (1): the operation declaring two 3xx and no 2xx has no `ok`: refused.
def test_c10_the_generator_refuses_the_two_redirect_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _generator_premise(tmp_path)
    stems = ("twoRedirects.moved-301", "twoRedirects.found-302")
    examples = _write(tmp_path / "examples", {stem: _files_v()[stem] for stem in stems})
    words = r"operation twoRedirects has no ok example"
    _generator_refuses("C10", tmp_path, _document({"/spin": _spin()}), examples, words)


# C11 — Part G: the generator reads an example's headers through the one door, and refuses a list.
def test_c11_the_generator_reads_through_the_one_door(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _generator_premise(tmp_path)
    body = {"summary": "x", "headers": [1, 2], "value": None}
    examples, _ = _changed(base, tmp_path / "examples", "startLogin.ok", body)
    _generator_refuses("C11", tmp_path, _doc_g(), examples, r"headers")


# C12 — D6: the stub refuses the operation declaring a 200 and a 204.
def test_c12_the_stub_refuses_the_200_and_204_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _table(tmp_path)
    examples = _write(tmp_path / "examples", _files_v())
    _stub_refuses("C12", _doc_v(), examples, r"operation listThings has no ok example")


# C13 — D6: the stub refuses the operation declaring two 3xx and no 2xx.
def test_c13_the_stub_refuses_the_two_redirect_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _table(tmp_path)
    stems = ("twoRedirects.moved-301", "twoRedirects.found-302")
    examples = _write(tmp_path / "examples", {stem: _files_v()[stem] for stem in stems})
    words = r"operation twoRedirects has no ok example"
    _stub_refuses("C13", _document({"/spin": _spin()}), examples, words)


# C14 — Part G: the stub reads an example's headers through the one door, and refuses a list.
def test_c14_the_stub_reads_through_the_one_door(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _table(tmp_path)
    body = {"summary": "x", "headers": [1, 2], "value": None}
    examples, _ = _changed(tmp_path / "g", tmp_path / "examples", "startLogin.ok", body)
    _stub_refuses("C14", _doc_g(), examples, r"headers")
