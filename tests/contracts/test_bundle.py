"""P7 contract bundler (T014): `redocly bundle` into one document per plane.

The fixtures under `fixtures/bundle/` are a multi-file document: the root
refers to a path item and a schema in sibling files. Every test bundles into
`tmp_path`, never into the tree.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.contracts.bundle import BundleError, bundle

FIXTURES = Path(__file__).parent / "fixtures" / "bundle"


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


def test_bundle_returns_the_output_path_and_writes_the_file(tmp_path: Path):
    # The bundler's job is one artifact on disk, at the path it was given.
    out = tmp_path / "bundled.yaml"
    assert bundle(FIXTURES / "root.yaml", out) == out
    assert out.is_file()


def test_bundled_document_has_only_internal_refs(tmp_path: Path):
    # A bundle is one self-contained file: no reference may point at another file.
    out = bundle(FIXTURES / "root.yaml", tmp_path / "bundled.yaml")
    refs = list(_refs(_load(out)))
    assert refs, "expected at least one internal $ref (Wrapped stays a ref)"
    assert all(ref.startswith("#/") for ref in refs), refs


def test_external_path_item_is_inlined_under_paths(tmp_path: Path):
    # `/a` was an external $ref in root.yaml; the bundle carries its content inline.
    out = bundle(FIXTURES / "root.yaml", tmp_path / "bundled.yaml")
    doc = _load(out)
    assert doc["paths"]["/a"]["get"]["operationId"] == "mut_probeGet"


def test_external_schema_is_collected_into_components(tmp_path: Path):
    # The schema from schemas.yaml must land once under components.schemas, keeping its marker.
    out = bundle(FIXTURES / "root.yaml", tmp_path / "bundled.yaml")
    doc = _load(out)
    assert doc["components"]["schemas"]["Text"]["x-kroker-content-class"] == "B"


def test_unresolved_external_ref_raises_bundle_error_and_leaves_no_output(tmp_path: Path):
    # A failed bundle must not leave a stale artifact behind, so a stale file is seeded first.
    out = tmp_path / "bundled.yaml"
    out.write_text("stale: true\n", encoding="utf-8")
    with pytest.raises(BundleError):
        bundle(FIXTURES / "broken.yaml", out)
    assert not out.exists()
