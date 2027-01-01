"""027 CR-P3-15, serving half, chaos: the board's renderers for the three keys the gateway serves.

The happy rows (tests/test_board_render_published.py) render codebase_map, research_brief and report
and pin the field coverage. These rows copy the premise (the key renders, or the happy coverage row
holds) and then apply ONE mutation: an oversize blob, malformed bytes, an unknown key, a renderer
that drops a field. Each refusal must come from the right check, so a premise that does not hold
today fails the row before the mutation runs.

Today every row is RED at premise: RENDERERS has no entry for the three keys, so the premise raises
UnknownArtifactKey. The mutations are written against the order render.py promises: key lookup,
then size, then parse (render.py, render_version_markdown).
"""

from __future__ import annotations

import pytest
import test_board_render_published as pub

from sdlc.board import render
from sdlc.board.render import (
    MAX_RENDER_BYTES,
    ArtifactTooLarge,
    ArtifactUnreadable,
    UnknownArtifactKey,
    render_version_markdown,
)
from sdlc.context.models import CodebaseMap

NEW_KEYS = ("codebase_map", "research_brief", "report")
TITLE = {"codebase_map": "Codebase map", "research_brief": "Research brief", "report": "Report"}
UNKNOWN_KEYS = ("pull_request", "codebase_mapp", "")
_BUILD = {
    "codebase_map": pub.codebase_map,
    "research_brief": pub.research_brief,
    "report": pub.run_summary,
}
# each malformed form is a blob the renderer must refuse as ArtifactUnreadable, never crash on
MALFORMED = {
    "truncated_json": lambda raw: raw[: len(raw) // 2],
    "invalid_utf8": lambda raw: b"\xff\xfe" + raw,
    "not_an_object": lambda raw: b"[]",
}


def _raw(key: str) -> bytes:
    return _BUILD[key]().model_dump_json().encode("utf-8")


def _render(key: str, raw: bytes) -> str:
    return render_version_markdown(key, raw, project="acme", version=pub.version(key))


def _premise(key: str) -> None:
    """The key renders its happy blob under its own title; the mutations need that first."""
    try:
        out = _render(key, _raw(key))
    except UnknownArtifactKey as err:
        pytest.fail(f"premise: {key!r} has no renderer yet: {err}", pytrace=False)
    assert out.startswith(f"# {TITLE[key]} -- acme\n"), out[:120]


# --- size: an oversize blob for a new key is refused as too large, before any parse --------------


@pytest.mark.parametrize("key", NEW_KEYS)
def test_rc01_an_oversize_blob_for_a_new_key_is_too_large_even_when_it_parses(key):
    _premise(key)
    # valid JSON padded with spaces past the cap: only the size check can refuse it
    raw = _raw(key).ljust(MAX_RENDER_BYTES + 1)
    with pytest.raises(ArtifactTooLarge):
        _render(key, raw)


@pytest.mark.parametrize("key", NEW_KEYS)
def test_rc02_a_blob_of_exactly_the_cap_still_renders(key):
    """The off-by-one edge of the same rule: the cap is inclusive of MAX_RENDER_BYTES."""
    _premise(key)
    raw = _raw(key).ljust(MAX_RENDER_BYTES)
    assert len(raw) == MAX_RENDER_BYTES
    assert _render(key, raw).startswith(f"# {TITLE[key]} -- acme\n")


# --- parse: malformed bytes for a new key are ArtifactUnreadable, not a crash --------------------


@pytest.mark.parametrize("form", sorted(MALFORMED))
@pytest.mark.parametrize("key", NEW_KEYS)
def test_rc03_malformed_bytes_for_a_new_key_are_unreadable_not_a_crash(key, form):
    _premise(key)
    raw = MALFORMED[form](_raw(key))
    with pytest.raises(ArtifactUnreadable):
        _render(key, raw)


# --- keys: an unknown key still has no renderer, once the three new ones exist ------------------


@pytest.mark.parametrize("unknown", UNKNOWN_KEYS)
def test_rc04_an_unknown_key_still_raises_unknown_after_the_renderers_land(unknown):
    """pull_request is served by the gateway, never by this module, so it stays unknown here."""
    _premise("codebase_map")
    with pytest.raises(UnknownArtifactKey):
        _render(unknown, _raw("codebase_map"))


# --- coverage: a renderer that drops a field fails the happy coverage row -----------------------


def _premise_coverage() -> None:
    try:
        pub.test_pub04_every_reachable_field_of_the_three_models_is_rendered_or_omitted()
    except UnknownArtifactKey as err:
        pytest.fail(f"premise: the three renderers do not exist yet: {err}", pytrace=False)


def _drops_hot_spots(obj):
    """A codebase_map renderer that shows every field but the hot spots."""
    assert isinstance(obj, CodebaseMap)
    return [obj.model_dump_json(exclude={"hot_spots"})]


def test_rc05_a_renderer_that_drops_a_field_fails_the_coverage_row(monkeypatch):
    _premise_coverage()
    monkeypatch.setitem(render.RENDERERS, "codebase_map", (CodebaseMap, _drops_hot_spots))
    with pytest.raises(AssertionError, match=r"CodebaseMap\.hot_spots"):
        pub.test_pub04_every_reachable_field_of_the_three_models_is_rendered_or_omitted()
