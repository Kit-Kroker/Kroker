"""P7 contract bundler (T014), chaos seat: edge cases around `bundle` and the plane mappings.

Complements `test_bundle.py` (the happy path). Every test bundles into `tmp_path`;
inputs that cannot exist as fixtures (garbage bytes, missing files) are built there too.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from scripts.contracts.bundle import PLANES, BundleError, bundle, output_for, root_for

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures" / "bundle"
CHAOS = Path(__file__).parent / "fixtures" / "bundle_chaos"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _refs(node: object):
    """Yield every `$ref` value anywhere in a parsed document."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _refs(item)


# --- the plane mappings ----------------------------------------------------


def test_planes_are_the_three_planes_in_order():
    # The CLI default bundles all planes in this order; a rename or reorder is a contract change.
    assert tuple(PLANES) == ("control-plane", "data-plane", "ingest")


@pytest.mark.parametrize("plane", ["control-plane", "data-plane", "ingest"])
def test_root_for_is_the_planes_openapi_document(plane: str):
    root = Path(root_for(plane))
    assert root.is_absolute()
    assert root.resolve() == REPO / "api" / plane / "openapi.yaml"
    assert root.is_file(), "the mapping must point at a real contract root"


@pytest.mark.parametrize("plane", ["control-plane", "data-plane", "ingest"])
def test_output_for_is_under_the_ignored_build_tree(plane: str):
    output = Path(output_for(plane))
    assert output.is_absolute()
    assert output.resolve() == REPO / "build" / "contracts" / f"{plane}.yaml"


def test_every_plane_maps_to_distinct_paths():
    # Two planes sharing an output would silently overwrite each other's bundle.
    assert len({Path(root_for(p)) for p in PLANES}) == len(PLANES)
    assert len({Path(output_for(p)) for p in PLANES}) == len(PLANES)


# --- inputs that must fail as BundleError, never as another exception ------


def _stale(out: Path) -> Path:
    out.write_text("stale: true\n", encoding="utf-8")
    return out


def test_missing_root_raises_bundle_error_and_leaves_no_output(tmp_path: Path):
    out = _stale(tmp_path / "bundled.yaml")
    with pytest.raises(BundleError):
        bundle(tmp_path / "does-not-exist.yaml", out)
    assert not out.exists()


def test_binary_garbage_root_raises_bundle_error_and_leaves_no_output(tmp_path: Path):
    root = tmp_path / "garbage.yaml"
    root.write_bytes(bytes(range(256)) * 4)
    out = _stale(tmp_path / "bundled.yaml")
    with pytest.raises(BundleError):
        bundle(root, out)
    assert not out.exists()


@pytest.mark.parametrize(
    ("label", "content"),
    [
        ("empty-file", ""),
        ("unclosed-flow-sequence", "a: [unclosed\n"),
        ("mapping-that-is-not-openapi", "just: a mapping\n"),
        ("scalar-document", "42\n"),
    ],
)
def test_unusable_root_text_raises_bundle_error(tmp_path: Path, label: str, content: str):
    root = tmp_path / f"{label}.yaml"
    root.write_text(content, encoding="utf-8")
    out = _stale(tmp_path / "bundled.yaml")
    with pytest.raises(BundleError):
        bundle(root, out)
    assert not out.exists()


def test_directory_as_root_raises_bundle_error(tmp_path: Path):
    root = tmp_path / "a-directory.yaml"
    root.mkdir()
    with pytest.raises(BundleError):
        bundle(root, tmp_path / "bundled.yaml")


def test_bundle_error_message_carries_the_cli_complaint(tmp_path: Path):
    # The contract: the message carries the CLI's stderr, so the failing ref is named.
    with pytest.raises(BundleError) as caught:
        bundle(FIXTURES / "broken.yaml", tmp_path / "bundled.yaml")
    assert "missing.yaml" in str(caught.value)


def test_node_missing_from_path_raises_bundle_error(tmp_path: Path, monkeypatch):
    # "raises BundleError ... when node or the CLI script cannot be run" -- not FileNotFoundError.
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    out = _stale(tmp_path / "bundled.yaml")
    with pytest.raises(BundleError):
        bundle(FIXTURES / "root.yaml", out)
    assert not out.exists()


def test_cli_timeout_raises_bundle_error(tmp_path: Path, monkeypatch):
    # The 120 s timeout surfaces as BundleError, not subprocess.TimeoutExpired.
    def hang(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="node", timeout=120)

    monkeypatch.setattr(subprocess, "run", hang)
    out = _stale(tmp_path / "bundled.yaml")
    with pytest.raises(BundleError):
        bundle(FIXTURES / "root.yaml", out)
    assert not out.exists()


# --- documents that must bundle -------------------------------------------


def test_nested_external_refs_are_all_internal_after_bundling(tmp_path: Path):
    # root -> outer.yaml -> inner.yaml: two hops of external refs collapse into one file.
    out = bundle(CHAOS / "nested-root.yaml", tmp_path / "bundled.yaml")
    doc = _load(out)
    refs = list(_refs(doc))
    assert refs and all(ref.startswith("#/") for ref in refs), refs
    schemas = doc["components"]["schemas"]
    assert schemas["Inner"]["x-kroker-content-class"] == "B"
    assert "Outer" in schemas


def test_document_without_refs_bundles_to_the_same_document(tmp_path: Path):
    out = bundle(CHAOS / "no-refs.yaml", tmp_path / "bundled.yaml")
    bundled = _load(out)
    if bundled.get("components") == {}:  # redocly adds an empty components map; semantically nil
        del bundled["components"]
    assert bundled == _load(CHAOS / "no-refs.yaml")


def test_bundle_returns_the_very_path_it_was_given(tmp_path: Path):
    # What comes back is what went in -- not a resolved or re-rooted copy.
    given = tmp_path / "sub" / ".." / "bundled.yaml"
    assert bundle(FIXTURES / "root.yaml", given) == given


def test_second_bundle_to_the_same_output_overwrites_cleanly(tmp_path: Path):
    out = tmp_path / "bundled.yaml"
    bundle(FIXTURES / "root.yaml", out)
    first = out.read_bytes()
    bundle(FIXTURES / "root.yaml", out)
    assert out.read_bytes() == first, "same input twice must give the same bytes (no append)"


def test_second_bundle_of_another_root_leaves_nothing_of_the_first(tmp_path: Path):
    out = tmp_path / "bundled.yaml"
    bundle(CHAOS / "nested-root.yaml", out)
    bundle(CHAOS / "no-refs.yaml", out)
    doc = _load(out)
    assert list(doc["paths"]) == ["/plain"]
    assert "components" not in doc or "Inner" not in doc["components"].get("schemas", {})


def test_missing_output_parents_are_created(tmp_path: Path):
    out = tmp_path / "deep" / "nested" / "bundled.yaml"
    assert not out.parent.exists()
    assert bundle(FIXTURES / "root.yaml", out) == out
    assert out.is_file()


def test_failed_bundle_after_a_good_one_removes_the_good_artifact(tmp_path: Path):
    # A stale-but-valid bundle is worse than none: a later failure must delete it.
    out = tmp_path / "bundled.yaml"
    bundle(FIXTURES / "root.yaml", out)
    assert out.is_file()
    with pytest.raises(BundleError):
        bundle(FIXTURES / "broken.yaml", out)
    assert not out.exists()


def test_bundling_does_not_write_into_the_fixture_directories(tmp_path: Path):
    before = {p: p.stat().st_mtime_ns for p in FIXTURES.rglob("*")} | {
        p: p.stat().st_mtime_ns for p in CHAOS.rglob("*")
    }
    bundle(FIXTURES / "root.yaml", tmp_path / "a.yaml")
    bundle(CHAOS / "nested-root.yaml", tmp_path / "b.yaml")
    after = {p: p.stat().st_mtime_ns for p in FIXTURES.rglob("*")} | {
        p: p.stat().st_mtime_ns for p in CHAOS.rglob("*")
    }
    assert after == before
