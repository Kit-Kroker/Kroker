"""Hook payload parsing of scripts/format_file.py (one script, every harness)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from scripts.format_file import hook_paths


def parse(monkeypatch: pytest.MonkeyPatch, payload: object) -> list[Path]:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return hook_paths()


def test_claude_code_payload(monkeypatch: pytest.MonkeyPatch):
    payload = {"tool_name": "Edit", "tool_input": {"file_path": "/r/a.py"}}
    assert parse(monkeypatch, payload) == [Path("/r/a.py")]


def test_antigravity_payload(monkeypatch: pytest.MonkeyPatch):
    payload = {"toolCall": {"name": "edit_file", "args": {"Path": "/r/b.ts", "Target": "x"}}}
    assert parse(monkeypatch, payload) == [Path("/r/b.ts")]


@pytest.mark.parametrize("payload", [{}, [], {"tool_input": "x"}, {"toolCall": {"args": None}}])
def test_unknown_payloads_yield_nothing(monkeypatch: pytest.MonkeyPatch, payload: object):
    assert parse(monkeypatch, payload) == []


def test_invalid_json_yields_nothing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert hook_paths() == []
